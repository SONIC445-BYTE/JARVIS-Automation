"""v3.24: skills ported from the old brain. Fake backends only; nothing
here touches real audio, the camera, the network or Windows APIs."""
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import pytest

from AgentCore.intent_router import IntentRouter
from AgentCore.skills import NormalizingRegistry, SkillRegistry, normalize
from AgentCore.skills import reminders, system, vision, weather
from AgentCore.skills.reminders import ReminderScheduler, ReminderStore, parse_when

NOW = datetime(2026, 12, 20, 18, 0)


@pytest.fixture(autouse=True)
def _no_audit(monkeypatch):
    calls = []
    monkeypatch.setattr("AgentCore.skills.base.audit_skill", lambda *a, **k: calls.append(a) or "")
    for mod in (reminders, system, vision):
        monkeypatch.setattr(mod, "audit_skill", lambda *a, **k: calls.append(a) or "")
    return calls


def reg(*skill_lists):
    r = NormalizingRegistry()
    for lst in skill_lists:
        for s in lst:
            r.add(s)
    return r


# ---------- spoken normalisation ----------

@pytest.mark.parametrize("said,expected", [
    ("set volume to forty five", "set volume to 45"),
    ("remind me to call ward at seven thirty p m", "remind me to call ward at 7:30 pm"),
    ("set an alarm for six o clock a m", "set an alarm for 6 am"),
    ("alarm for seven oh five a.m.", "alarm for 7:05 am"),
    ("brightness one hundred percent", "brightness 100 percent"),
])
def test_normalize(said, expected):
    assert normalize(said) == expected


# ---------- reminders ----------

def test_parse_when():
    assert parse_when("in an hour", NOW) == datetime(2026, 12, 20, 19, 0)
    assert parse_when("at 12 am", NOW) == datetime(2026, 12, 21, 0, 0)
    assert parse_when("at 12:30 pm", NOW) == datetime(2026, 12, 21, 12, 30)
    assert parse_when("for 6 am", NOW) is None                     # "for" only for alarms
    assert parse_when("for 6 am", NOW, allow_for=True) == datetime(2026, 12, 21, 6, 0)
    assert parse_when("at 7:30 pm", NOW) == datetime(2026, 12, 20, 19, 30)
    assert parse_when("at 5 pm", NOW) == datetime(2026, 12, 21, 17, 0)   # passed today -> tomorrow
    assert parse_when("in 10 minutes", NOW) == datetime(2026, 12, 20, 18, 10)
    assert parse_when("at 19:30", NOW) == datetime(2026, 12, 20, 19, 30)
    assert parse_when("at 7", NOW) is None          # ambiguous: ask, don't guess
    assert parse_when("at 13 pm", NOW) is None


def test_reminder_round_trip(tmp_path):
    store = ReminderStore(tmp_path / "r.json")
    r = reg(reminders.make_skills(store, clock=lambda: NOW))
    out = r.run("remind me to check the drip at seven thirty p m")
    assert out.ok and "check the drip" in out.text and "7:30 PM today" in out.text
    assert r.run("set an alarm for six a m").ok
    listed = r.run("what are my reminders")
    assert "check the drip" in listed.text and "alarm" in listed.text
    said = []
    sched = ReminderScheduler(said.append, store, clock=lambda: datetime(2026, 12, 21, 6, 1))
    assert len(sched.tick()) == 2
    assert said == ["Missed reminder from 7:30 PM yesterday: check the drip.", "Alarm! It's time."]
    assert sched.tick() == []                        # spoken once only
    assert r.run("what are my reminders").text == "You have no reminders or alarms."


def test_reminder_without_time_asks(tmp_path):
    r = reg(reminders.make_skills(ReminderStore(tmp_path / "r.json"), clock=lambda: NOW))
    out = r.run("remind me to call the lab")
    assert not out.ok and "When" in out.text
    assert ReminderStore(tmp_path / "r.json").pending() == []


def test_clear_reminders(tmp_path):
    store = ReminderStore(tmp_path / "r.json")
    r = reg(reminders.make_skills(store, clock=lambda: NOW))
    r.run("remind me in 5 minutes to stretch")
    assert "Cleared 1" in r.run("cancel all reminders").text
    assert store.pending() == []


# ---------- volume / brightness / mic / speaker ----------

class FakeLevel:
    def __init__(self, v=50, stuck=None):
        self.v, self.stuck, self.muted = v, stuck, False

    def get(self):
        return self.v

    def set(self, pct):
        self.v = self.stuck if self.stuck is not None else pct

    def set_mute(self, m):
        self.muted = m


def test_volume_set_reads_back(_no_audit):
    vol = FakeLevel()
    r = reg(system.make_skills(volume=vol, brightness=FakeLevel()))
    out = r.run("set volume to forty")
    assert out.ok and out.text == "Volume is now 40 percent." and vol.v == 40
    assert r.run("turn the volume up").text == "Volume is now 50 percent."
    assert r.run("what's the volume").text == "Volume is at 50 percent."
    assert r.run("mute").text == "Muted." and vol.muted
    assert any(c[0] == "volume" for c in _no_audit)


def test_brightness_mismatch_is_reported():
    r = reg(system.make_skills(volume=FakeLevel(), brightness=FakeLevel(stuck=30)))
    out = r.run("set brightness to 80")
    assert not out.ok and "80" in out.text and "30" in out.text


def test_missing_windows_library_is_honest():
    class NoWmi:
        def get(self):
            raise ImportError("No module named 'wmi'", name="wmi")

    out = reg(system.make_skills(volume=FakeLevel(), brightness=NoWmi())).run("brightness 50")
    assert not out.ok and "wmi" in out.text


@pytest.mark.parametrize("level,word", [
    ({"rms": 0.0, "peak": 0, "device": "Mic"}, "silence"),
    ({"rms": 5000.0, "peak": 32767, "device": "Mic"}, "clipping"),
    ({"rms": 10.0, "peak": 200, "device": "Mic"}, "very low"),
    ({"rms": 900.0, "peak": 9000, "device": "Mic"}, "working"),
])
def test_mic_judgement(level, word):
    assert word in system.judge_mic(level)


def test_speaker_check_does_not_invent_a_score():
    class Audio:
        def play_tone(self):
            return "Speakers (Realtek)"

    out = reg(system.make_skills(volume=FakeLevel(), brightness=FakeLevel(), audio=Audio())).run("test the speakers")
    assert out.ok and "Realtek" in out.text and "%" not in out.text and "percent" not in out.text


# ---------- weather ----------

def fake_http(url, params):
    if "geocoding" in url:
        return {"results": [{"name": params["name"].title(), "latitude": 22.4, "longitude": 86.9}]}
    return {"current": {"temperature_2m": 24.6, "relative_humidity_2m": 61, "weather_code": 2},
            "daily": {"temperature_2m_max": [29.1], "temperature_2m_min": [15.2], "precipitation_probability_max": [10]}}


def test_weather_named_place():
    out = reg(weather.make_skills(http=fake_http, home=lambda: "")).run("what's the weather in jhargram")
    assert out.ok and out.text.startswith("In Jhargram it's 25 degrees with partly cloudy")
    assert "high 29, low 15, 10 percent chance of rain" in out.text


def test_weather_needs_a_place():
    out = reg(weather.make_skills(http=fake_http, home=lambda: "")).run("weather")
    assert not out.ok and "Which city" in out.text


def test_weather_offline_is_honest():
    def boom(url, params):
        raise ConnectionError("no route")
    out = reg(weather.make_skills(http=boom, home=lambda: "Kolkata")).run("weather")
    assert not out.ok and "offline" in out.text


# ---------- camera / image generation ----------

class FakeVision:
    def __init__(self, model="moondream:latest", captured=True):
        self.model, self.captured, self.seen = model, captured, []

    def pick_model(self):
        return self.model

    def capture(self, path):
        path.write_bytes(b"png")
        self.seen.append(path)
        return self.captured

    def describe(self, model, path, question):
        return "A stethoscope on a desk."


def test_camera_describes_locally_and_deletes_photo(_no_audit):
    v = FakeVision()
    out = reg(vision.make_skills(vision=v)).run("what do you see")
    assert out.ok and out.text == "A stethoscope on a desk."
    assert not v.seen[0].exists()
    assert any(c[0] == "camera" for c in _no_audit)


def test_camera_without_vision_model():
    out = reg(vision.make_skills(vision=FakeVision(model=None))).run("what do you see")
    assert not out.ok and "ollama pull" in out.text


def test_camera_capture_failure():
    out = reg(vision.make_skills(vision=FakeVision(captured=False))).run("what can you see")
    assert not out.ok and "couldn't take a picture" in out.text


def test_vision_code_sends_photos_only_to_local_ollama():
    src = Path(vision.__file__).read_text()
    assert "https://api.deepinfra.com" not in src and "https://api.airforce" not in src
    assert vision.OLLAMA.startswith("http://localhost") or vision.OLLAMA.startswith("http://127.")


def test_image_generation_off_by_default(monkeypatch):
    monkeypatch.delenv("JARVIS_IMAGE_API_URL", raising=False)
    monkeypatch.delenv("JARVIS_IMAGE_API_KEY", raising=False)
    out = reg(vision.make_skills(vision=FakeVision())).run("generate an image of a heart diagram")
    assert not out.ok and "off" in out.text


# ---------- routing ----------

@pytest.fixture(scope="module")
def router():
    return IntentRouter()


@pytest.mark.parametrize("said,skill", [
    ("remind me to open whatsapp at 7 pm", "reminders"),
    ("cancel all reminders", "clear_reminders"),
    ("set volume to fifty", "volume_set"),
    ("turn the volume down", "volume_step"),
    ("check the mic", "mic_check"),
    ("what's the weather in kolkata", "weather"),
    ("what do you see", "camera_describe"),
    ("generate an image of a lung", "image_generation"),
])
def test_router_sends_skills_to_skill_lane(router, said, skill):
    intent = router.classify(said)
    assert intent.handler == "skill" and intent.extracted_entities["skill"] == skill


@pytest.mark.parametrize("said", ["open notepad", "cancel", "yes", "what is diabetes", "explain the weather system of india"])
def test_router_leaves_other_lanes_alone(router, said):
    assert router.classify(said).handler != "skill"


def test_a_skill_bug_is_reported_not_swallowed():
    from AgentCore.skills import Skill

    def broken(m, t):
        raise RuntimeError("oops")

    r = SkillRegistry([Skill("x", [r"^x$"], broken)])
    out = r.run("x")
    assert not out.ok and "RuntimeError" in out.text


# ---------- v3.24 review fixes ----------

@pytest.mark.parametrize("said,what,when", [
    ("remind me at seven p m to call ward", "call ward", datetime(2026, 12, 20, 19, 0)),           # F2
    ("remind me in 1 hour to check vitals", "check vitals", datetime(2026, 12, 20, 19, 0)),        # F2
    ("remind me in an hour to check vitals", "check vitals", datetime(2026, 12, 20, 19, 0)),
    ("remind me to prepare for 2 admissions at 9 pm", "prepare for 2 admissions", datetime(2026, 12, 20, 21, 0)),  # F4
    ("remind me to tell no one at nine thirty p m", "tell no one", datetime(2026, 12, 20, 21, 30)),  # F4: own words
    ("remind me to fix the IV line at 7 30 pm", "fix the IV line", datetime(2026, 12, 20, 19, 30)),
    ("remind me about the 3 discharges in ten minutes", "the 3 discharges", datetime(2026, 12, 20, 18, 10)),
])
def test_reminder_wording_and_time(tmp_path, said, what, when):
    store = ReminderStore(tmp_path / "r.json")
    out = reg(reminders.make_skills(store, clock=lambda: NOW)).run(said)
    assert out.ok, out.text
    item = store.pending()[0]
    assert item["text"] == what and datetime.fromisoformat(item["when"]) == when
    assert " to to " not in out.text


def test_two_times_asks(tmp_path):
    store = ReminderStore(tmp_path / "r.json")
    out = reg(reminders.make_skills(store, clock=lambda: NOW)).run("remind me at 8 pm to check bed 4 in 2 hours")
    assert not out.ok and "two times" in out.text and store.pending() == []


def test_two_stores_on_one_file_do_not_lose_writes(tmp_path):   # F1
    import threading
    path = tmp_path / "r.json"
    a, b = ReminderStore(path), ReminderStore(path)
    stop = threading.Event()

    def churn():
        while not stop.is_set():
            b.take_due(datetime(2000, 1, 1))

    t = threading.Thread(target=churn)
    t.start()
    try:
        for i in range(200):
            a.add("reminder", datetime(2030, 1, 1), f"r{i}")
    finally:
        stop.set()
        t.join()
    assert len(a.load()) == 200
    assert not list(tmp_path.glob("*.tmp"))


def test_corrupt_store_is_kept_aside_not_overwritten(tmp_path):   # F1
    path = tmp_path / "r.json"
    path.write_text("{not json")
    store = ReminderStore(path)
    store.add("reminder", datetime(2030, 1, 1), "x")
    kept = list(tmp_path.glob("r.corrupt-*.json"))
    assert len(kept) == 1 and kept[0].read_text() == "{not json"
    assert len(store.load()) == 1


def test_scheduler_waits_until_it_may_speak_but_toasts_at_once(tmp_path):   # F5, F7
    store = ReminderStore(tmp_path / "r.json")
    store.add("reminder", datetime(2026, 12, 20, 18, 0), "turn patient")
    said, toasts, asleep = [], [], [False]
    s = ReminderScheduler(said.append, store, clock=lambda: datetime(2026, 12, 20, 18, 0),
                          can_speak=lambda: asleep[0], notify_fn=toasts.append)
    assert s.tick() == [] and said == [] and toasts == ["Reminder: turn patient."]
    asleep[0] = True
    assert len(s.tick()) == 1 and said == ["Reminder: turn patient."]
    assert s.tick() == [] and toasts == ["Reminder: turn patient."]


def test_level6_hook_skips_skills():   # F3
    src = Path(__file__).resolve().parents[1].joinpath("jarvis.py").read_text(encoding="utf-8")
    assert 'if intent.handler not in ("skill", "llm") and feature_enabled("level6_engine"):' in src
    assert src.index("--- ADDITION: Level-6 Engine Hook ---") < src.index('if intent.handler == "skill"')


def test_camera_refuses_remote_ollama():   # F6
    assert vision.is_loopback("http://localhost:11434") and vision.is_loopback("http://127.0.0.1:11434")
    assert vision.is_loopback("http://[::1]:11434")
    assert not vision.is_loopback("http://192.168.1.20:11434") and not vision.is_loopback("https://ollama.example.com")
    out = reg(vision.make_skills(vision=vision.LocalVision("http://10.0.0.5:11434"))).run("what do you see")
    assert not out.ok and "stay local" in out.text


def test_image_key_never_over_plain_http(monkeypatch):   # F6
    monkeypatch.setenv("JARVIS_IMAGE_API_URL", "http://images.example.com/v1/images/generations")
    monkeypatch.setenv("JARVIS_IMAGE_API_KEY", "k")
    out = reg(vision.make_skills(vision=FakeVision())).run("generate an image of a kidney")
    assert not out.ok and "https" in out.text


@pytest.mark.parametrize("said", ["create a photo album", "draw blood at 7 pm", "make a picture frame"])
def test_not_image_generation(router, said):   # F8
    intent = router.classify(said)
    assert intent.extracted_entities.get("skill") != "image_generation"


@pytest.mark.parametrize("said,skill", [
    ("check weather in kolkata", "weather"),
    ("set volume level 30", "volume_set"),
    ("check brightness percentage", "brightness_get"),
    ("remind me to fix the IV line at 7 pm", "reminders"),
])
def test_old_phrases_still_work(router, said, skill):   # F7
    assert router.classify(said).extracted_entities.get("skill") == skill


def test_late_voice_is_worded_at_speaking_time_and_checked_per_item(tmp_path):   # review C1
    store = ReminderStore(tmp_path / "r.json")
    store.add("reminder", datetime(2026, 12, 20, 18, 0), "turn patient")
    store.add("reminder", datetime(2026, 12, 20, 18, 0), "check sugar")
    now = [datetime(2026, 12, 20, 18, 0)]
    gate = iter([False, True, False])
    said = []
    s = ReminderScheduler(said.append, store, clock=lambda: now[0], can_speak=lambda: next(gate, False),
                          max_hold_s=3600)
    assert s.tick() == []                      # in a conversation: held
    now[0] = datetime(2026, 12, 20, 18, 20)
    assert len(s.tick()) == 1                  # one spoken, then the user woke JARVIS
    assert said == ["Missed reminder from 6:00 PM today: turn patient."]


@pytest.mark.parametrize("var", ["HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY"])
@pytest.mark.parametrize("path", ["/api/tags", "/redirect302", "/redirect307"])
def test_local_ollama_calls_ignore_environment_proxy(monkeypatch, var, path):   # review P1
    """A counting fake proxy in the environment must get 0 requests, direct
    or after a same-host redirect (which must not be followed at all)."""
    import http.server
    import threading
    from AgentCore.local_http import local_get, local_post

    class Local(http.server.BaseHTTPRequestHandler):
        def _answer(self):
            if self.path.startswith("/redirect"):
                self.send_response(int(self.path[-3:]))
                self.send_header("Location", "/api/tags")
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            body = b'{"ok": true}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            self._answer()

        def do_POST(self):
            self.rfile.read(int(self.headers.get("Content-Length") or 0))
            self._answer()

        def log_message(self, *a):
            pass

    hits = []

    class Proxy(http.server.BaseHTTPRequestHandler):
        def _count(self):
            hits.append(self.path)
            self.send_response(502)
            self.send_header("Content-Length", "0")
            self.end_headers()

        do_GET = do_POST = do_CONNECT = _count

        def log_message(self, *a):
            pass

    servers = [http.server.HTTPServer(("127.0.0.1", 0), Local), http.server.HTTPServer(("127.0.0.1", 0), Proxy)]
    for srv in servers:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "NO_PROXY"):
            monkeypatch.delenv(name, raising=False)
            monkeypatch.delenv(name.lower(), raising=False)
        proxy = f"http://127.0.0.1:{servers[1].server_port}"
        monkeypatch.setenv(var, proxy)
        monkeypatch.setenv(var.lower(), proxy)
        url = f"http://127.0.0.1:{servers[0].server_port}{path}"
        g = local_get(url, timeout=5)
        p = local_post(url, json={"image": "x"}, timeout=5)
        assert hits == []
        if path == "/api/tags":
            assert g.json() == {"ok": True} and p.json() == {"ok": True}
        else:
            assert g.status_code == p.status_code == int(path[-3:])   # not followed
    finally:
        for srv in servers:
            srv.shutdown()


def test_llm_engine_uses_proxy_free_helper():   # review P1
    src = Path(__file__).resolve().parents[1].joinpath("AgentCore", "llm_engine.py").read_text(encoding="utf-8")
    assert "requests.post(" not in src and src.count("_local_post(") >= 5
