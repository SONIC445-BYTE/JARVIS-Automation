"""JARVIS from a phone (Stage 1c): who may, what, and what goes back. Telegram is
played by a stand-in; the router, the skills' names and the login are real."""
import json
import queue
import threading
import time

import pytest

from AgentCore.intent_router import IntentRouter
from AgentCore.remote import login as lg
from AgentCore.remote import telegram
from AgentCore.remote.gate import HELP, NOT_FROM_A_PHONE, Asked, Busy, Gate

ME, STRANGER = 111, 222


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0

    def __call__(self):
        return self.t


@pytest.fixture
def world(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_REMOTE_KEY", "a" * 43 + "=")
    monkeypatch.setattr("platform_adapters.availability.AvailabilityChecker.is_available", lambda *a, **k: True)
    w = type("World", (), {})()
    w.now, w.ran, w.recorded, w.result = Clock(), [], [], (True, True, "Letter for Asha Pal - Notepad is open.")
    keys = iter(bytes([n]) * 32 for n in range(1, 50))
    w.login = lg.Login(tmp_path, w.now, new_key=lambda: next(keys))

    def run(what):
        w.ran.append(what)
        if isinstance(w.result, Exception):
            raise w.result
        return w.result
    w.gate = Gate(w.login, IntentRouter(), run, run, record=lambda *a: w.recorded.append(a), now=w.now)
    w.say = lambda text, person=ME, private=True, late=0: w.gate.answer(Asked(person, private, text, w.now() - late))
    w.code = lambda shift=0: lg.one_time_code(w.login.secret, int(w.now() // 30) + shift)
    w.pair = lambda person=ME: w.say(f"pair {w.login.start_pairing()}", person)
    return w


def test_the_code_is_the_one_every_authenticator_app_shows():
    # RFC 6238, appendix B (SHA-1, last six of the eight digits)
    for t, want in ((59, "287082"), (1111111109, "081804"), (1234567890, "005924"), (20000000000, "353130")):
        assert lg.one_time_code(b"12345678901234567890", t // 30) == want


def test_the_whole_way(world):
    assert world.say("open notepad") is None  # nobody is paired: silence
    assert "paired" in world.pair()
    assert "six-digit code" in world.say("open notepad") and world.ran == []
    assert world.say(world.code()) == HELP
    assert world.say("open notepad") == "It's open."  # never what the window is called
    assert world.ran[0].adapter == "text_editor" and world.ran[0].action == "open_app"
    assert world.say("lock") == "Locked." and "six-digit" in world.say("open notepad")


def test_a_stranger_gets_silence_whatever_he_sends(world):
    code = world.login.start_pairing()
    wrong = "00000000" if code != "00000000" else "11111111"
    assert [world.say(t, STRANGER) for t in ("hello", world.code(), "open notepad", f"pair {wrong}", "lock")] == [None] * 5
    assert world.say(f"pair {code}", ME, private=False) is None  # in a group
    assert "paired" in world.say(f"pair {code}", ME)
    assert world.say(f"pair {code}", STRANGER) is None  # used once
    world.say(world.code(), ME)
    assert world.say("open notepad", STRANGER) is None and world.ran == []


def test_pairing_ends_after_five_minutes_and_after_five_tries(world):
    code = world.login.start_pairing()
    world.now.t += 301
    assert world.say(f"pair {code}") is None
    code = world.login.start_pairing()
    for n in range(5):
        assert world.say(f"pair {(int(code) + 1 + n) % 10 ** 8:08d}") is None
    assert world.say(f"pair {code}") is None


def test_a_code_works_once_and_not_an_old_one(world):
    world.pair()
    code = world.code()
    assert world.say(code) == HELP
    assert "already used" in world.say(code)
    world.now.t += 30
    assert "already used" in world.say(code) and world.say(world.code()) == HELP
    assert "isn't right" in world.say(lg.one_time_code(world.login.secret, int(world.now() // 30) + 5))


def test_guessing_is_locked_longer_each_time(world):
    world.pair()
    for wait in (15, 30, 60):
        good = world.code(1)
        for n in range(5):
            got = world.say(f"{(int(good) + 7 + n) % 10 ** 6:06d}")
        assert got == f"Too many wrong codes. Try again in {wait + (1 if wait == 15 else 1)} minutes." or str(wait) in got
        assert "Too many" in world.say(world.code())  # not even the right one
        again = lg.Login(world.login._file.parent, world.now)  # and not after a restart
        assert again.locked_for() > wait * 60 - 5 and not again.open(ME, world.code())
        world.now.t += wait * 60 + 60
    assert world.say(world.code()) == HELP


def test_a_session_ends_by_itself(world):
    world.pair(), world.say(world.code())
    world.now.t += 599
    assert world.say("open notepad") == "It's open."
    world.now.t += 601
    assert "six-digit" in world.say("open notepad")
    world.say(world.code())
    for _ in range(8):
        world.now.t += 500
        world.say("help")
    assert "six-digit" in world.say("open notepad")  # an hour at most, however busy


def test_an_edited_or_broken_file_pairs_nobody(world):
    world.pair(), world.say(world.code())
    f = world.login._file
    saved = json.loads(f.read_text())
    for bad in (json.dumps({"about": {**saved["about"], "person": STRANGER}, "hmac": saved["hmac"]}), "{", "[]", json.dumps({"about": {"person": STRANGER}})):
        f.write_text(bad)
        world.now.t += 31
        assert world.say(world.code(), STRANGER) is None and world.say("open notepad", STRANGER) is None and world.say("open notepad") is None
    assert world.ran == []


def test_a_late_message_is_not_done(world):
    world.pair(), world.say(world.code())
    assert "late" in world.say("open notepad", late=3600) and world.ran == []
    assert "late" in world.say(world.code(1), late=3600)


@pytest.mark.parametrize("text", [
    "type he is stable in notepad", "send hello to mom on whatsapp", "read my whatsapp messages", "read my unread gmail", "close tab", "press save in word",
    "search google for asha pal", "play lofi on youtube", "next patient", "show the patient list", "who is next", "check the discharge summary for asha pal",
    "open whatsapp and send hello to mom", "open notepad then type hello", "save notepad to c drive", "describe what you see", "what can i press in notepad",
    "write a python script that deletes files", "delete all reminders", "clear my reminders", "what are my reminders", "check the microphone", "what is the volume",
    "log a thought in rhinal", "open", "yes", "calculate 5 plus 5", "go to example.com", "open powershell; shutdown", "run setup again", "turn brightness up",
])
def test_everything_else_is_refused(world, text):
    world.pair(), world.say(world.code())
    assert world.say(text) == NOT_FROM_A_PHONE and world.ran == []


@pytest.mark.parametrize("text,reply", [("remind me to call the ward at 7 pm", "The reminder is set."), ("set volume to 40", "The volume is changed."),
                                        ("mute", "Done."), ("close notepad", "It's closed.")])
def test_a_change_asks_first_and_any_answer_but_yes_is_no(world, text, reply):
    world.pair(), world.say(world.code())
    assert "yes or no" in world.say(text) and world.ran == []
    assert world.say("yes") == reply and len(world.ran) == 1
    for no in ("no", "yes but later", "open notepad", "ok wait"):
        world.say(text)
        assert world.say(no) == "Okay, I didn't do it." and len(world.ran) == 1
    world.say(text)
    world.now.t += 121
    assert "too long ago" in world.say("yes") and len(world.ran) == 1
    world.say(text), world.say("lock"), world.say(world.code(1))
    assert world.say("yes") == NOT_FROM_A_PHONE and len(world.ran) == 1


def test_what_goes_back_never_holds_what_is_on_the_screen(world):
    world.pair(), world.say(world.code())
    replies = []
    for world.result in ((True, True, "Asha Pal 9831"), (True, False, "Asha Pal 9831"), (False, False, "Asha Pal 9831"), OSError("Asha Pal 9831"), Busy()):
        for text in ("open notepad", "close notepad", "yes", "remind me to see bed 4 at 7 pm", "yes"):
            replies.append(world.say(text))
    assert not any("Asha" in r or "9831" in r for r in replies) and any("Someone is using" in r for r in replies)
    assert not any("Asha" in str(x) for x in world.recorded)
    world.result = (True, True, "It is 24 degrees in Jhargram.")
    assert world.say("what is the weather in jhargram") == "It is 24 degrees in Jhargram."


# ---------------------------------------------------------------- Telegram

def _update(n, text, sender=ME, kind="private", **more):
    return {"update_id": n, "message": {"from": {"id": sender}, "chat": {"id": sender, "type": kind}, "text": text, "date": 1_800_000_000, **more}}


def test_each_message_is_handled_once_even_after_a_crash(world, tmp_path):
    asked, box = [], [_update(5, "open notepad"), _update(6, "boom"), _update(7, "open notepad")]

    def http(method, about, key, wait):
        asked.append((method, about))
        return [u for u in box if u["update_id"] >= about["offset"]] if method == "getUpdates" else {}
    seen = []

    class G:
        def answer(self, m):
            seen.append(m.text)
            if m.text == "boom":
                raise RuntimeError("crash")
    t = telegram.Telegram(G(), "k", http, tmp_path)
    with pytest.raises(RuntimeError):
        t.once()
    assert telegram.Telegram(G(), "k", http, tmp_path).once() == 1  # a new start goes on after the crash
    assert seen == ["open notepad", "boom", "open notepad"]


@pytest.mark.parametrize("update", [
    _update(1, "open notepad", kind="group"), {"update_id": 1}, {"update_id": 1, "message": {"text": "open notepad"}}, _update(1, None),
    _update(1, "open notepad", forward_origin={"type": "user"}), {"update_id": 1, "message": {"from": {"id": ME, "is_bot": True}, "chat": {"id": ME, "type": "private"}, "text": "open notepad"}},
    {"update_id": 1, "edited_message": _update(1, "open notepad")["message"]}])
def test_only_a_persons_own_private_message_counts(world, tmp_path, update):
    world.pair(), world.say(world.code())
    sent = []
    t = telegram.Telegram(world.gate, "k", lambda m, a, k, w: [update] if m == "getUpdates" else sent.append(a), tmp_path)
    assert t.once() == 1 and world.ran == [] and sent == []


def test_the_token_is_never_printed(world, tmp_path, capsys):
    import requests
    key = "12345:SECRET"
    t = telegram.Telegram(world.gate, key, lambda *a: (_ for _ in ()).throw(requests.ConnectionError(f"https://api.telegram.org/bot{key}/getUpdates")), tmp_path)
    t._stop.wait = lambda s: t._stop.set()
    t._run()
    out = capsys.readouterr()
    assert "no connection" in out.out and "SECRET" not in out.out + out.err


def test_it_is_off_and_only_true_turns_it_on(tmp_path, monkeypatch):
    assert telegram.enabled() is False
    for text, want in (("enabled: true", True), ("enabled: 'true'", False), ("enabled: 1", False), ("enabled: yes please", False), ("", False), ("[", False)):
        monkeypatch.setattr(telegram.Path, "read_text", lambda self, encoding=None, text=text: text)
        assert telegram.enabled() is want


# ---------------------------------------------------------------- on JARVIS's own thread

@pytest.fixture
def service():
    import jarvis
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s._remote_jobs, s._remote_lock = queue.Queue(), threading.Lock()
    return s


def test_a_phone_waits_for_its_turn_and_gives_up_for_good(service):
    ran = []
    with pytest.raises(Busy):
        service._at_the_pc(lambda: ran.append(1), wait=0.05)
    service._do_remote_job()
    assert ran == []  # "I didn't do it" stays true
    threading.Timer(0.05, service._do_remote_job).start()
    assert service._at_the_pc(lambda: (True, True, "x"), wait=5) == (True, True, "x")
    threading.Timer(0.05, service._do_remote_job).start()
    with pytest.raises(ValueError):
        service._at_the_pc(lambda: (_ for _ in ()).throw(ValueError()), wait=5)


def test_nothing_starts_while_it_is_off(service, monkeypatch):
    monkeypatch.setattr(telegram, "token", lambda: pytest.fail("not even the token is read"))
    service._start_remote()


# ---------------------------------------------------------------- review of 9de7fa2e

def test_a_lost_phone_is_shut_out_for_good(world):  # F3, F6
    world.pair(), world.say(world.code())
    old_code, old_file = world.code, world.login._file.read_text()
    old_secret = world.login.secret
    world.login.forget()
    assert world.say("open notepad") is None
    world.pair()  # the same Telegram account, set up again
    old = lg.one_time_code(old_secret, int(world.now() // 30))
    assert "isn't right" in world.say(old)
    assert world.say(world.code()) == HELP
    world.login.close()
    world.login._file.write_text(old_file)  # an old copy put back
    assert world.say(world.code(1)) is None and world.say("open notepad") is None and world.ran == []


@pytest.mark.parametrize("zero", ["\u09e6", "\u0966", "\uff10"])
def test_codes_in_other_digits(world, zero):  # F6
    other = lambda t: "".join(chr(ord(zero) + int(c)) for c in t)  # noqa: E731
    assert "paired" in world.say("pair " + other(world.login.start_pairing()))
    assert world.say(other(world.code())) == HELP


def test_the_token_stays_out_of_a_detailed_log(world, tmp_path, caplog):  # F6
    import logging
    telegram.Telegram(world.gate, "12345:SECRET", lambda *a: [], tmp_path)
    with caplog.at_level(logging.DEBUG, logger="urllib3.connectionpool"):
        logging.getLogger("urllib3.connectionpool").debug('%s "%s %s"', "https://api.telegram.org:443", "POST", "/bot12345:SECRET/getUpdates")
        logging.getLogger("urllib3.connectionpool").debug("something else")
    assert "SECRET" not in caplog.text and "something else" in caplog.text


def test_the_record_says_phone_and_no_words(service):  # F2
    from AgentCore import audit_trail
    from AgentCore.skills.base import audit_skill
    threading.Timer(0.05, service._do_remote_job).start()
    service._at_the_pc(lambda: (audit_skill("reminders", "add_reminder", "see Asha Pal", "remind me to see Asha Pal at 7 pm", True), True, "")[0:3], wait=5)
    e = audit_trail.get_clinical_audit_log().get_entries()[-1]
    assert e["source"] == "phone" and "Asha" not in json.dumps(e)
    audit_skill("reminders", "add_reminder", "x", "said at the PC", True)
    assert audit_trail.get_clinical_audit_log().get_entries()[-1]["source"] == "voice"


def test_a_phone_waits_while_someone_types(service, monkeypatch):  # F5
    monkeypatch.setattr("platform_adapters.verify.idle_seconds", lambda: 2.0)
    ran = []
    timer = threading.Timer(0.02, service._do_remote_job)
    timer.start()
    with pytest.raises(Busy):
        service._at_the_pc(lambda: ran.append(1), wait=0.2)
    assert ran == []


def test_logins_and_strangers_are_recorded_as_phone_too(service, monkeypatch, tmp_path):  # review of c7c774e9, F3
    from AgentCore import audit_trail
    monkeypatch.setenv("JARVIS_REMOTE_KEY", "a" * 43 + "=")
    monkeypatch.setenv("JARVIS_REMOTE_DIR", str(tmp_path))
    monkeypatch.setattr(telegram, "enabled", lambda: True)
    monkeypatch.setattr(telegram, "token", lambda: "k")
    monkeypatch.setattr(telegram.Telegram, "start", lambda self: None)
    service._router = IntentRouter()
    service._start_remote()
    assert service._remote.gate.answer(Asked(STRANGER, True, "hello", time.time())) is None
    e = audit_trail.get_clinical_audit_log().get_entries()[-1]
    assert e["source"] == "phone" and e["outcome"]["ok"] is False and "hello" not in json.dumps(e)
