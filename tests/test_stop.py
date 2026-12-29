"""Stop at any moment: the Escape key or the word "stop" ends what JARVIS is doing (AgentCore/halt.py)."""
import ast
import json
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

import jarvis
from AgentCore import agent_loop, halt
from AgentCore.intent import Intent
from AgentCore.skills.base import Skill, SkillRegistry, SkillResult, after_yes
from AgentCore.ui_executor import ExecutionStatus, UIExecutor
from platform_adapters.gui_backend import GUIBackend
from tests.test_agent_supervised import Connector, _talk
from tests.test_main_ear import ears  # noqa: F401  (a fixture)

ROOT = Path(__file__).resolve().parent.parent


# ------------------------------------------------------------ the hands
def _hands():
    b = GUIBackend.__new__(GUIBackend)
    b.pyautogui, b.keyboard = mock.Mock(), None
    return b


@pytest.mark.parametrize("act", [lambda b: b.hotkey("ctrl", "s"), lambda b: b.type_text("abc"), lambda b: b.press("enter"), lambda b: b.press("escape"),
                                 lambda b: b.click(1, 2), lambda b: b.open_command(["x"]), lambda b: b.open_url_in_chrome("https://x.test"),
                                 lambda b: b.activate_window("Notepad"), lambda b: b.close_window("Notepad")])
def test_after_a_stop_no_key_and_no_click(act):
    b = _hands()
    halt.tell()
    with mock.patch("subprocess.Popen") as opened, pytest.raises(halt.Stopped):
        act(b)
    assert b.pyautogui.mock_calls == [] and not opened.called


def test_a_long_text_ends_in_the_middle():
    b, typed = _hands(), []
    b.pyautogui.typewrite.side_effect = lambda t: (typed.append(t), halt.tell() if len(typed) == 2 else None)
    with pytest.raises(halt.Stopped):
        b.type_text("x" * 500)
    assert sum(map(len, typed)) == 40
    halt.forget()
    typed.clear()
    b.pyautogui.typewrite.side_effect = typed.append
    b.type_text("the whole text, longer than twenty letters")
    assert "".join(typed) == "the whole text, longer than twenty letters"


def test_waiting_ends_at_once():
    threading.Timer(0.1, halt.tell).start()
    began = time.time()
    with pytest.raises(halt.Stopped):
        halt.sleep(20)
    assert time.time() - began < 2
    from platform_adapters import verify
    with mock.patch.object(verify, "window_titles", return_value=[]), pytest.raises(halt.Stopped):
        verify.wait_for_title("Notepad", timeout=20)


#: What changes something on the PC, by the name it is called with.
_ACTS = {"startfile", "typewrite", "PostMessageW", "SetValue", "SetForegroundWindow", "Popen"}
_ON_A_PAGE = {"click", "fill", "type", "press", "goto"}
_NOT_AN_ACTION = {  # starts JARVIS's own helper, or shows a picture that was just made
    ("platform_adapters/by_picture.py", "_start"), ("platform_adapters/by_picture.py", "__init__"), ("AgentCore/skills/vision.py", "_open")}


def test_everything_that_acts_asks_first():
    """A new connector that forgets halt.check() fails here."""
    missing = []
    for path in sorted((ROOT / "platform_adapters").glob("*.py")):
        for f in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(f, ast.FunctionDef):
                continue
            calls = [n.func for n in ast.walk(f) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)]
            acts = [c for c in calls if c.attr in _ACTS or c.attr in _ON_A_PAGE and ast.unparse(c.value).split(".")[0] in (
                "pyautogui", "locator", "compose") or c.attr in _ON_A_PAGE and "_page" in ast.unparse(c.value)]
            asks = any(ast.unparse(c) in ("halt.check", "halt.sleep") for c in calls)
            name = (path.relative_to(ROOT).as_posix(), f.name)
            if acts and not asks and name not in _NOT_AN_ACTION:
                missing.append(name + (ast.unparse(acts[0]),))
    assert [m for m in missing if m[1] != "_press"] == []  # GUIBackend.press asks for it


# ------------------------------------------------------------ the action engine and the skills
class Careless:
    """Catches every Exception and goes on with the next key, as a connector might."""
    REACHES_PEOPLE = False
    last_report, last_verified = "", None

    def __init__(self):
        self.backend = _hands()

    def supports(self, action):
        return True

    def open_app(self):
        for key in "abc":
            try:
                self.backend.press(key)
                halt.tell()
            except Exception:
                pass
        return True


def _run(adapter, action="open_app"):
    e = UIExecutor()
    e._adapters = {"notes": adapter}
    return e.execute_intent(Intent(adapter="notes", action=action, target="x", message="hello", source_text="open notes"))


def test_a_connector_cannot_swallow_a_stop_and_it_is_written_down():
    from AgentCore import boundary_ledger
    adapter = Careless()
    with mock.patch.object(boundary_ledger, "record") as noted, mock.patch("AgentCore.audit_trail.emit_clinical_action") as audit:
        audit.return_value = SimpleNamespace(ok=True)
        r = _run(adapter)
    assert adapter.backend.pyautogui.press.call_count == 1
    assert r.status is ExecutionStatus.STOPPED and not r.ok and r.error == halt.STOPPED
    assert audit.call_args.kwargs["outcome_status"] == "stopped" and noted.call_args.kwargs["reason_code"] == "status:stopped"


def test_a_message_that_was_stopped_may_have_gone_out():
    adapter = Careless()
    adapter.REACHES_PEOPLE = True
    with mock.patch("platform_adapters.adapter_base.send_or_draft", side_effect=halt.Stopped):
        assert _run(adapter, "send_message").error == halt.STOPPED_MESSAGE
    assert jarvis._told(SimpleNamespace(success=False, message=halt.STOPPED_MESSAGE)) == halt.STOPPED_MESSAGE


def test_a_stopped_skill():
    def handler(m, said):
        halt.tell()
        halt.check()
    with mock.patch("AgentCore.skills.base.audit_skill", return_value="") as audit:
        r = SkillRegistry([Skill("press", ["^go$"], handler, changes_state=True)]).run("go")
        assert (r.ok, r.text) == (False, halt.STOPPED) and audit.call_args.args[:2] == ("press", "stopped")
        halt.forget()
        r = after_yes("press", "go", lambda: handler(None, ""))
        assert r.text == halt.STOPPED and audit.call_count == 2


def test_told_before_it_began_nothing_is_done():
    ran = []
    skills = SkillRegistry([Skill("remind", ["^go$"], lambda m, s: ran.append(1) or SkillResult("set"), changes_state=True)])
    adapter = Careless()
    halt.tell()
    assert skills.run("go").text == after_yes("remind", "go", lambda: ran.append(1)).text == halt.NOT_BEGUN
    r = _run(adapter)
    assert (r.status, r.error) == (ExecutionStatus.STOPPED, halt.NOT_BEGUN)
    assert ran == [] and adapter.backend.pyautogui.mock_calls == []


def test_a_picture_that_is_being_made_is_not_kept_and_not_opened(tmp_path, monkeypatch):
    import requests

    from AgentCore.skills import vision
    for k, v in (("URL", "https://pictures.test"), ("KEY", "k")):
        monkeypatch.setenv(f"JARVIS_IMAGE_API_{k}", v)
    monkeypatch.setenv("JARVIS_IMAGE_DIR", str(tmp_path))
    slow = threading.Event()
    maker = vision.ImageGenerator()
    maker.show = mock.Mock()
    skills = SkillRegistry(vision.make_skills(imagegen=maker))
    threading.Timer(0.2, halt.tell).start()
    began = time.time()
    with mock.patch.object(requests, "post", side_effect=lambda *a, **k: slow.wait(20)), mock.patch("AgentCore.skills.base.audit_skill", return_value=""):
        r = skills.run("draw a picture of a lamp")
        if r.confirm is not None:
            r = after_yes("image_generation", "x", r.confirm)
        slow.set()
    assert r.text == halt.STOPPED and time.time() - began < 3 and not maker.show.called and list(tmp_path.iterdir()) == []


# ------------------------------------------------------------ look-ups and thinking
def test_a_slow_look_up_is_left_alone():
    done, began = threading.Event(), time.time()
    threading.Timer(0.1, halt.tell).start()
    with pytest.raises(halt.Stopped):
        halt.unless_told(done.wait, 20)
    done.set()
    assert time.time() - began < 2
    halt.forget()
    assert halt.unless_told(lambda a, b: a + b, 1, b=2) == 3
    with pytest.raises(ValueError):
        halt.unless_told(int, "x")


def test_an_answer_ends_while_it_is_still_being_thought_of():
    closed, go = threading.Event(), threading.Event()

    def model():
        try:
            yield "One. "
            go.wait(20)
            yield "Two. "
            yield "Three. "
        finally:
            closed.set()
    threading.Timer(0.2, halt.tell).start()
    began = time.time()
    assert list(halt.pieces(model())) == ["One. "] and time.time() - began < 2
    go.set()
    assert closed.wait(2), "the model writes on"
    halt.forget()
    assert list(halt.pieces(iter("abc"))) == ["a", "b", "c"]
    with pytest.raises(ZeroDivisionError):
        list(halt.pieces(1 / 0 for _ in "a"))


def test_nothing_more_of_the_answer_is_spoken():
    s, spoken = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService), []
    s._llm = SimpleNamespace(chat_stream=lambda m, y: iter(["One is here. ", "Two is here. ", "Three is here. "]))
    s._speak = lambda t: (spoken.append(t), halt.tell())
    s._stream_and_speak_chat([], "")
    assert spoken == ["One is here."]


# ------------------------------------------------------------ the conversation
class Stopping(Connector):
    def _do(self, *a):
        halt.tell("the test")
        return super()._do(*a)


@pytest.mark.parametrize("mode", ["auto", "supervised"])
def test_a_plan_ends_after_the_step_and_says_what_is_left(mode):
    n, c, spoken = _talk("open notepad and then open calculator", "yes", "yes", "yes", mode=mode, notepad=Stopping())
    assert len(n.calls) == 1 and c.calls == []
    assert any("I was told to stop. I stopped there. Not done: open calculator." in t for t in spoken)


def test_a_step_stopped_in_the_middle_may_be_half_done():
    p = agent_loop.plan_from(["a", "b"]) if hasattr(agent_loop, "plan_from") else agent_loop.Plan(
        "x", [agent_loop.Step(t, "t", next(iter(agent_loop.UNATTENDED_CLASSES)), False) for t in ("open a", "open b")])

    def do(step):
        halt.tell()
        halt.check()
    end = agent_loop.run(p, do, lambda q: True, lambda t: None, going=lambda: not halt.asked())
    assert "I was told to stop during step 1, so it may be half done. I stopped there. Not done: open b." == end


def test_a_stopped_question_is_not_answered_by_a_later_yes():
    ran = []
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s._running, s._last_activity = True, time.time()
    s._pending_install = s._pending_resume = s._pending_level6_apply = None
    s._pending_skill = ("close", "close it", lambda: ran.append(1) or SkillResult("closed"))
    s._speak, s._set_state, s._return_to_sleep = mock.Mock(), mock.Mock(), mock.Mock()
    s._offer_new_words, s._tell_ear_trouble = mock.Mock(), mock.Mock()
    assert s._after_stop("Shall I close it?", SimpleNamespace(handler="skill", extracted_entities={})) == "Okay, I won't do it."
    assert s._pending_skill is None

    s._pending_skill = ("close", "close it", lambda: ran.append(1) or SkillResult("closed"))
    halt.tell()  # while JARVIS was still asking

    class STT:
        def listen_once(self, **k):
            s._running = False
            return "goodbye"
    s._stt = STT()
    s._conversation_loop()
    assert ran == [] and s._pending_skill is None and not halt.asked()
    assert s._speak.call_args_list[0].args[0] == "Okay, I won't do it."

    s._running, s._pending_resume = True, jarvis.PendingResume("send hello to rahul on whatsapp web", "sign in")
    s._handle_resume = mock.Mock(return_value="sent")
    halt.tell()  # the page asked for a sign-in, and the person had enough
    replies = ["yes", "goodbye"]
    s._stt = SimpleNamespace(listen_once=lambda **k: replies.pop(0))
    s._router, s._odav, s._pending_plan = mock.Mock(), None, None
    s._router.classify.side_effect = s._router.route.side_effect = KeyboardInterrupt
    try:
        s._conversation_loop()
    except (KeyboardInterrupt, AttributeError):
        pass  # "yes" went on as an ordinary sentence; what matters is that nothing was resumed
    assert not s._handle_resume.called and s._pending_resume is None


def test_the_phone_is_told_and_its_thread_lives():
    import queue
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    job = {"do": mock.Mock(side_effect=halt.Stopped), "ready": threading.Event(), "state": "waiting"}
    s._remote_jobs, s._remote_lock = queue.Queue(), threading.Lock()
    s._remote_jobs.put(job)
    with mock.patch.object(jarvis.PersistentWakeService, "_someone_is_typing", return_value=False):
        s._do_remote_job()
    assert job["answer"] == (False, False, halt.STOPPED) and "error" not in job and job["ready"].is_set()


def test_a_held_key_hushes_once():
    hushed, until = [], time.time() + 0.6
    with mock.patch.object(halt, "key_down", side_effect=lambda meaning=0x8001: time.time() < until and halt._awake.is_set()):
        halt._quiet.append(lambda: hushed.append(1))
        halt.get_ready(halt._quiet[0], sign=False)
        with halt.job(new=True):
            time.sleep(1.0)
            assert halt.asked() and len(hushed) == 1


def test_a_stop_in_the_start_menu_or_before_an_install_ends_only_that():
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    with mock.patch("platform_adapters.any_app.open_from_words", side_effect=halt.Stopped), mock.patch.object(jarvis, "_ledger") as noted, \
            mock.patch("AgentCore.skills.base.audit_skill", return_value="") as audit:
        assert s._try_start_menu("open paint") is True
    assert s._start_menu_reply == halt.STOPPED and audit.call_args.kwargs["ok"] is False and noted.call_args.kwargs["reason_code"] == "start_menu:stopped"
    from platform_adapters import winget_installer
    halt.tell()
    with mock.patch.object(winget_installer.subprocess, "run") as run:
        assert not winget_installer.install("x", "winget").ok and not run.called


def test_what_is_said_after_a_stop():
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s._pending_install = s._pending_level6_apply = s._pending_skill = None

    def after(text, handler, skill=""):
        return s._after_stop(text, SimpleNamespace(handler=handler, extracted_entities={"skill": skill}))
    assert after(f"Failed: {halt.STOPPED} (Audit record could not be written)", "action").startswith("Failed: You told me to stop")
    assert after("A long answer about kidneys.", "llm") == "Okay."
    assert after("It is 24 degrees.", "skill", "weather") == "Okay."
    assert after("Volume is 40.", "skill", "volume_set") == "That had already started, so it went through. Volume is 40."
    assert after(halt.STOPPED, "action") == halt.STOPPED
    assert after("I couldn't find Notepad.", "action") == "I couldn't find Notepad."  # nothing went through


def test_a_stop_that_nobody_caught_does_not_end_jarvis():
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s._wake_event, s.state = threading.Event(), jarvis.JarvisState.EXECUTION
    s._wake_event.set()
    s._handle_wake_detected = mock.Mock(side_effect=halt.Stopped)
    s._speak, s._return_to_sleep = mock.Mock(), mock.Mock()
    s._pending_skill = ("close", "close it", None)
    s._wait_for_work()
    assert s._speak.call_args.args == (halt.STOPPED,) and s._return_to_sleep.called and s._pending_skill is None


# ------------------------------------------------------------ key, ear and sign
def test_when_the_key_the_ear_and_the_sign_are_on():
    class Ear:
        on = False

        def start(self):
            self.on = True

        def stop(self):
            self.on = False
    ear, sign = Ear(), mock.Mock()
    with mock.patch.object(halt, "_ear", ear), mock.patch.object(halt, "_sign", sign):
        s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
        s.state, s._state_lock = jarvis.JarvisState.SLEEP, threading.Lock()
        S = jarvis.JarvisState
        for state, on in ((S.THINK, True), (S.LISTEN, False), (S.EXECUTION, True), (S.SPEAK, True), (S.SLEEP, False)):
            s._set_state(state)
            assert (halt._awake.is_set(), ear.on, sign.show.call_args.args[0]) == (on, on, on), state
        with halt.job():  # a plan asks something: the microphone belongs to the answer, the key still works
            s._set_state(S.LISTEN)
            assert (halt._awake.is_set(), ear.on) == (True, False)
        assert not halt._awake.is_set()
        halt.tell()
        with halt.job(new=True):
            assert not halt.asked()


def test_a_plans_question_ends_with_escape(ears):
    began = time.time()
    assert ears([""] * 9000).listen_once(3, answer=True) in (None, "") and time.time() - began > 0.5
    halt.tell()
    began = time.time()
    assert ears(["yes"] * 9000).listen_once(20, answer=True) is None and time.time() - began < 2


def test_the_voice_is_hushed_and_ready_again():
    from AgentCore.tts_engine import TTSEngine
    t = TTSEngine.__new__(TTSEngine)
    t._interrupt, t._speaker, t._current_process, t._backend = threading.Event(), mock.Mock(), None, "sapi"
    t.stop()
    time.sleep(0.1)
    assert t._interrupt.is_set() and t._speaker.stop.called and t._speaker.get_ready.called


class Heard:
    """A recogniser that writes what the test says."""

    def __init__(self, *pieces):
        self.pieces = list(pieces)

    def AcceptWaveform(self, _):
        self.now = self.pieces.pop(0)
        return self.now.startswith("=")

    def Result(self):
        return json.dumps({"text": self.now[1:]})

    def PartialResult(self):
        return json.dumps({"partial": self.now})

    def Reset(self):
        pass


@pytest.mark.parametrize("pieces, mode, stops", [
    (["", "stop", "stop"], "quiet", True), (["jarvis", "jarvis stop", "jarvis stop"], "quiet", True), (["=please stop now"], "quiet", True),
    (["stop", "stop [unk]", "stop [unk]", "stop [unk]"], "quiet", False), (["=[unk] stop"], "quiet", False), (["jarvis", "jarvis", "=jarvis"], "quiet", False),
    ([""] * 9, "over its voice", False), (["[unk] stop", "[unk] stop", "[unk] stop [unk]", "[unk] stop [unk]"] + ["[unk] stop [unk]"] * 6, "over its voice", True),
    (["[unk] stop", "[unk]", "[unk] [unk]", "=[unk]"], "over its voice", False), (["=[unk] stop"], "over its voice", False),
    (["[unk] stop"] * 9, "careful", False), (["[unk] jarvis stop"] * 9, "careful", True)])
def test_which_words_stop(pieces, mode, stops):
    from WakeService.stop_ear import Listener
    ear = Listener(Heard(*pieces))
    assert any([ear.hears_stop(b"", mode) for _ in list(pieces)]) is stops


def test_jarvis_does_not_stop_itself():
    from WakeService.stop_ear import mode_for
    assert [mode_for(t) for t in ("", "The volume is at forty.", "Step two of three.", "I stopped there.")] == ["quiet", "over its voice", "careful", "careful"]


def test_the_switch_for_the_word(tmp_path):
    assert halt.word_is_on()
    f = tmp_path / "x.yaml"
    f.write_text("enabled: false")
    assert not halt.word_is_on(f) and halt.word_is_on(tmp_path / "none.yaml")


@pytest.mark.skipif(sys.platform != "win32", reason="the real key and the real window")
def test_escape_on_a_real_windows():
    import ctypes
    user = ctypes.windll.user32

    def tap():
        user.keybd_event(0x1B, 1, 0, 0)
        time.sleep(0.03)
        user.keybd_event(0x1B, 1, 2, 0)
    hushed = []
    halt.get_ready(lambda: hushed.append(1), sign=False)
    tap()  # nobody is working: Escape is not for JARVIS
    time.sleep(0.3)
    assert not halt.asked()
    with halt.job(new=True):
        time.sleep(0.3)
        assert not halt.asked(), "an old Escape counted"
        for _ in range(10):
            GUIBackend().press("escape")  # JARVIS's own
        time.sleep(0.3)
        assert not halt.asked(), "JARVIS stopped itself"
        tap()
        began = time.time()
        while not halt.asked() and time.time() - began < 3:
            time.sleep(0.01)
        assert halt.asked() and hushed
        print(f"Escape was noticed after {time.time() - began:.2f} s")


@pytest.mark.skipif(sys.platform != "win32", reason="the real window")
def test_the_sign_on_a_real_windows():
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL("user32")
    user.GetForegroundWindow.restype = wintypes.HWND

    def windows_of(pid):
        found = []

        @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        def look(hwnd, _):
            owner = wintypes.DWORD()
            user.GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(owner))
            if owner.value == pid and user.IsWindowVisible(wintypes.HWND(hwnd)):
                found.append(hwnd)
            return True
        user.EnumWindows(look, 0)
        return found

    def until(want, seconds=15):
        end = time.time() + seconds
        while time.time() < end:
            if bool(windows_of(sign._process.pid)) is want:
                return True
            time.sleep(0.05)
        return False
    front = user.GetForegroundWindow()
    sign = halt.Sign()
    sign.start()
    process = sign._process
    try:
        sign.show(True)
        assert until(True), "no sign"
        window = windows_of(process.pid)[0]
        style = user.GetWindowLongW(wintypes.HWND(window), -20)
        kept_out = wintypes.DWORD()
        user.GetWindowDisplayAffinity(wintypes.HWND(window), ctypes.byref(kept_out))
        assert style & 0x20 and style & 0x08000000 and style & 0x80, hex(style)
        time.sleep(0.3)
        assert user.GetForegroundWindow() not in (window, None) or not front, "the sign took the keyboard"
        assert user.GetForegroundWindow() == front
        print("kept out of pictures:", hex(kept_out.value))
        sign.show(False)
        assert until(False), "the sign stays"
    finally:
        sign.close()
    assert process.poll() is not None
