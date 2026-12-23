"""Phase 6 (v3.25): JARVIS must not say "done" unless it checked.
Each test is one of the failures seen in the recorded live run
(run 50983551661, 2026-12-22)."""
from itertools import chain, repeat
from unittest import mock

import pytest

from AgentCore.command_router import CommandRouter
from platform_adapters import notepad_box, verify
from platform_adapters.calculator_adapter import CalculatorAdapter, _normalize_expression, evaluate
from platform_adapters.text_editor_adapter import TextEditorAdapter
from platform_adapters.youtube_adapter import YouTubeAdapter, first_video_id


class Log:
    def info(self, *a, **k):
        pass


class Backend:
    def __init__(self):
        self.typed, self.keys, self.commands = [], [], []

    def activate_window(self, title, exclude_process_names=None, programs=None, exact=False):
        return True

    def open_command(self, c):
        self.commands.append(c)
        return True

    def type_text(self, t):
        self.typed.append(t)

    def press(self, k):
        self.keys.append(k)

    def hotkey(self, *k):
        self.keys.append("+".join(k))

    def click(self, x, y):
        raise AssertionError("no blind clicks")


# D34 -- "type patient in bed four is stable in notepad" typed only "patient"
@pytest.mark.parametrize("said,msg", [
    ("type patient in bed four is stable in notepad", "patient in bed four is stable"),
    ("note meet the team on monday in notepad", "meet the team on monday"),
    ("play songs about love on spotify", "songs about love"),
])
def test_dictated_text_keeps_inner_words(said, msg):
    assert CommandRouter().resolve(said).message == msg


def _editor(before, after, note=""):
    """`after` is what the note shows once the text was put in."""
    a = TextEditorAdapter(logger=Log(), backend=Backend())
    box = {"text": before, "added": []}

    def add(_box, text):
        box["added"].append(text)
        box["text"] = after
        return True
    p = [mock.patch("platform_adapters.text_editor_adapter.sys.platform", "win32"),
         mock.patch.object(verify, "wait_for_title", return_value="Untitled - Notepad"),
         mock.patch.object(notepad_box, "find", return_value=(7, "")),
         mock.patch.object(notepad_box, "is_in_front", return_value=True),
         mock.patch.object(notepad_box, "note_name", return_value=note),
         mock.patch.object(notepad_box, "read", side_effect=lambda _b: box["text"]),
         mock.patch.object(notepad_box, "add_at_end", side_effect=add),
         mock.patch("platform_adapters.any_app.dialog_open", return_value=False),
         mock.patch("platform_adapters.text_editor_adapter.time.sleep")]
    return a, box, p


def run_with(patches, fn):
    for p in patches:
        p.start()
    try:
        return fn()
    finally:
        for p in patches:
            p.stop()


def test_notepad_success_only_when_text_is_on_screen():
    a, b, p = _editor("", "patient in bed four is stable\r\n")
    assert run_with(p, lambda: a.send_message("notepad", "patient in bed four is stable")) is True
    assert a.last_report.startswith("Typed in Notepad") and a.last_verified is True


def test_notepad_half_typed_is_a_failure():
    a, b, p = _editor("", "patient\r\n")
    assert run_with(p, lambda: a.send_message("notepad", "patient in bed four is stable")) is False
    assert "doesn't show it" in a.last_report and a.last_verified is False


def test_notepad_text_that_was_already_there_doesnt_count():   # review F6
    a, b, p = _editor("view\r\n", "view\r\n")
    assert run_with(p, lambda: a.send_message("notepad", "view")) is False


def test_notepad_unreadable_document_says_so():
    a, b, p = _editor(None, None)
    assert run_with(p, lambda: a.send_message("notepad", "x y")) is False
    assert "didn't type anything" in a.last_report and b["added"] == []


def test_a_note_goes_on_its_own_line_after_what_was_there():
    a, b, p = _editor("yesterday", "yesterday\r\npatient stable\r\n")
    assert run_with(p, lambda: a.send_message("notepad", "patient\nstable")) is True
    assert b["added"] == ["\r\npatient stable\r\n"]
    assert a.last_report == "Added to the unsaved note that was already open: patient stable"


def test_it_says_which_saved_note_got_the_text():  # review N2
    a, b, p = _editor("yesterday", "yesterday\r\npatient stable\r\n", note="bed 4.txt")
    assert run_with(p, lambda: a.send_message("notepad", "patient stable")) is True
    assert a.last_report == "Added to the note bed 4.txt, which already had text: patient stable"


def test_two_notepads_open_is_a_question_not_a_guess():  # review N1
    a, b, p = _editor("", "x")
    p[2] = mock.patch.object(notepad_box, "find", return_value=(None, "2 Notepad windows are open."))
    a.open_app = mock.Mock()
    assert run_with(p, lambda: a.send_message("notepad", "x")) is False
    a.open_app.assert_not_called()
    assert b["added"] == [] and "2 Notepad windows" in a.last_report


@pytest.mark.parametrize("first", [notepad_box.NOT_RUNNING, notepad_box.NO_ONE_BOX])
def test_it_waits_for_the_text_box(first):  # review F1; and "open notepad", then "type" at once (live run 51253274571)
    a, b, p = _editor("", "x\r\n")
    answers = iter([(None, first), (None, notepad_box.NO_ONE_BOX), (None, notepad_box.NO_ONE_BOX), (7, "")])
    p[2] = mock.patch.object(notepad_box, "find", side_effect=lambda: next(answers))
    a.open_app = mock.Mock()
    assert run_with(p, lambda: a.send_message("notepad", "x")) is True
    assert a.open_app.call_count == (first == notepad_box.NOT_RUNNING) and a.last_verified is True


def test_a_notepad_behind_is_shown_never_opened_twice():  # review F2
    a, b, p = _editor("", "x\r\n")
    p[3] = mock.patch.object(notepad_box, "is_in_front", return_value=False)
    a.open_app = mock.Mock()
    assert run_with(p, lambda: a.send_message("notepad", "x")) is True
    a.open_app.assert_not_called()


def test_a_slow_notepad_is_not_called_a_failure():  # review N3
    a, b, p = _editor("", "")
    p[6] = mock.patch.object(notepad_box, "add_at_end", return_value=False)
    assert run_with(p, lambda: a.send_message("notepad", "x")) is True
    assert a.last_verified is None and "can't tell" in a.last_report


def test_no_key_is_ever_pressed_to_type_a_note():  # keys go to whatever is in front (F4)
    a, b, p = _editor("", "hello\r\n")
    assert run_with(p, lambda: a.send_message("notepad", "hello")) is True
    assert a.backend.typed == []


def test_notepad_never_types_when_it_did_not_open():
    b = Backend()
    a = TextEditorAdapter(logger=Log(), backend=b)
    with mock.patch("platform_adapters.text_editor_adapter.sys.platform", "win32"), \
            mock.patch.object(verify, "wait_for_title", return_value=""):
        assert a.send_message("notepad", "hello") is False
    assert b.typed == [] and "didn't type" in a.last_report


# D35 -- "calculate twelve times eight" was sent as words; display showed 0
def test_calculator_gets_numbers_and_the_right_answer():
    assert _normalize_expression("twelve times eight") == "12*8"
    assert evaluate("12*8") == 96 and evaluate("__import__('os')") is None


def _calc(display, focus=True):
    b = Backend()
    b.activate_window = lambda *a, **k: focus
    a = CalculatorAdapter(logger=Log(), backend=b)
    a._in_front = lambda: focus  # its own checks: test_right_window_only.py
    with mock.patch("sys.platform", "win32"), \
            mock.patch.object(verify, "wait_for_title", return_value="Calculator"), \
            mock.patch.object(verify, "calculator_display", return_value=display), \
            mock.patch("platform_adapters.calculator_adapter.time.sleep"):
        ok = a.calculate(message="twelve times eight")
    return ok, a, b


def test_calculator_confirms_display():
    ok, a, b = _calc(96.0)
    assert ok and b.typed == ["12*8"] and a.last_report == "twelve times eight is 96. Calculator shows the same."


@pytest.mark.parametrize("shown", [0.0, 960.0, 9.6])                # review F2
def test_calculator_wrong_display_is_a_failure(shown):
    ok, a, _ = _calc(shown)
    assert not ok and "should be 96" in a.last_report


def test_calculator_with_an_unreadable_display_gets_no_keys():        # review K1
    ok, a, b = _calc(None)
    assert not ok and b.typed == [] and "is 96" in a.last_report and "didn't type" in a.last_report


def test_calculator_no_focus_no_typing():                           # review F4
    ok, a, b = _calc(96.0, focus=False)
    assert not ok and b.typed == []


def test_calculator_display_parsing():
    assert verify._num("Display is 96") == 96 and verify._num("1,234.5") == 1234.5
    assert verify.same_number(96.0, 96) and not verify.same_number(960.0, 96)


def test_calculator_refuses_non_arithmetic():
    a = CalculatorAdapter(logger=Log(), backend=Backend())
    assert a.calculate(message="the meaning of life") is False
    assert "couldn't turn" in a.last_report


# D36 -- YouTube "play" clicked the Windows Start button and said OK
def test_youtube_finds_a_real_video_id():
    html = 'x "videoId":"dQw4w9WgXcQ" y "videoId":"aaaaaaaaaaa"'
    assert first_video_id("lofi", fetch=lambda u: html) == "dQw4w9WgXcQ"
    assert first_video_id("lofi", fetch=lambda u: "no results") is None


def test_youtube_play_opens_video_and_checks_title():
    a = YouTubeAdapter(logger=Log(), backend=Backend())
    titles = iter(["lofi music - YouTube", "Lofi Girl - beats to relax - YouTube"])
    with mock.patch("platform_adapters.youtube_adapter.first_video_id", return_value="dQw4w9WgXcQ"), \
            mock.patch.object(a, "open_url_verified", return_value=True) as opened, \
            mock.patch.object(verify, "wait_for_active_page", side_effect=lambda *x, **k: next(titles)), \
            mock.patch.object(verify, "window_text", return_value="Lofi Girl ... Subscribe"), \
            mock.patch("platform_adapters.youtube_adapter.time.sleep"):
        assert a.play(message="lofi music") is True
    opened.assert_called_with("https://www.youtube.com/watch?v=dQw4w9WgXcQ", expect=r".+ - YouTube$")
    assert a.last_report == "I opened the YouTube video: Lofi Girl - beats to relax." and a.last_verified is True


def test_youtube_bot_wall_is_not_playing():          # 3rd recorded run
    a = YouTubeAdapter(logger=Log(), backend=Backend())
    titles = iter(["cozy winter music - YouTube"])
    with mock.patch("platform_adapters.youtube_adapter.first_video_id", return_value="dQw4w9WgXcQ"), \
            mock.patch.object(a, "open_url_verified", return_value=True), \
            mock.patch.object(verify, "wait_for_active_page", side_effect=lambda *x, **k: next(titles)), \
            mock.patch.object(verify, "window_text", return_value="Sign in to confirm you\u2019re not a bot"), \
            mock.patch("platform_adapters.youtube_adapter.time.sleep"):
        assert a.play(message="lofi music") is False
    assert "isn't playing" in a.last_report and a.last_verified is False


# Review F1/F3: real Chrome titles; the browser's own name never counts
def test_page_part_strips_the_browser_name():
    assert verify.page_part("Google Chrome") == ""
    assert verify.page_part("New Tab - Google Chrome") == "New Tab"
    assert verify.page_part("Lofi Girl - YouTube - Google Chrome") == "Lofi Girl - YouTube"
    assert verify.page_part("lofi - Google Search - Google Chrome") == "lofi - Google Search"


@pytest.mark.parametrize("active,ok", [
    ("Google Chrome", False), ("New Tab - Google Chrome", False), ("Sign in to Chrome - Google Chrome", False),
    ("jhargram - Google Search - Google Chrome", True), ("Google - Google Chrome", True),
    ("google_notes.txt - Notepad", False),
])
def test_google_check_needs_a_google_page_in_front(active, ok):
    from platform_adapters.google_adapter import GoogleAdapter
    with mock.patch.object(verify, "active_title", return_value=active), \
            mock.patch("platform_adapters.verify.time.sleep"):
        got = verify.wait_for_active_page(GoogleAdapter.PAGE_TITLE_PATTERN, timeout=0)
    assert bool(got) is ok


# D36/D37 -- web pages: handed to Chrome, never typed; the foreground page must match
class WebBackend(Backend):
    def __init__(self, ok=True):
        super().__init__()
        self.urls, self.ok = [], ok

    def open_url_in_chrome(self, url):
        self.urls.append(url)
        return self.ok


def test_page_open_failure_is_reported():
    b = WebBackend()
    a = YouTubeAdapter(logger=Log(), backend=b)
    with mock.patch.object(verify, "wait_for_active_page", return_value=""), \
            mock.patch.object(verify, "window_titles", return_value=["Google Chrome"]):
        assert a.open_url_verified("https://www.youtube.com") is False
    assert b.urls == ["https://www.youtube.com"] and b.typed == [] and b.keys == []
    assert "didn't appear" in a.last_report


def test_chrome_first_run_screen_is_named():
    a = YouTubeAdapter(logger=Log(), backend=WebBackend())
    with mock.patch.object(verify, "wait_for_active_page", return_value=""), \
            mock.patch.object(verify, "window_titles", return_value=["Sign in to Chrome - Google Chrome"]):
        assert a.open_url_verified("https://www.youtube.com") is False
    assert "first-time setup" in a.last_report


def test_page_open_success_names_the_page():
    a = YouTubeAdapter(logger=Log(), backend=WebBackend())
    with mock.patch.object(verify, "wait_for_active_page", return_value="YouTube"):
        assert a.open_url_verified("https://www.youtube.com") is True
    assert a.last_report == "YouTube is open: YouTube." and a.last_verified is True


# D37 -- focus refused by Windows must not surface as "Error code 0"
def test_bring_to_front_never_raises():
    from platform_adapters.gui_backend import GUIBackend
    g = GUIBackend.__new__(GUIBackend)

    class Win:
        title = "Google Chrome"

        def activate(self):
            raise Exception("Error code from Windows: 0 - The operation completed successfully.")

        def minimize(self):
            pass

        def restore(self):
            pass

    class PA:
        @staticmethod
        def getActiveWindow():
            return Win()

    g.pyautogui = PA
    with mock.patch("platform_adapters.gui_backend.time.sleep"):
        assert g._bring_to_front(Win(), "Chrome") is True

    class Unreadable:
        @staticmethod
        def getActiveWindow():
            raise RuntimeError("no access")

    g.pyautogui = Unreadable                                  # review F4: unsure = not focused
    with mock.patch("platform_adapters.gui_backend.time.sleep"):
        assert g._bring_to_front(Win(), "Chrome") is False


# The connector's checked sentence reaches what JARVIS says
def test_report_flows_into_result():
    from AgentCore.ui_executor import UIExecutor

    class A:
        last_report = ""

        def supports(self, action):
            return True

        def calculate(self, target="", message=""):
            self.last_report = "12 times 8 is 96. Calculator shows the same."
            return True

    ex = UIExecutor.__new__(UIExecutor)
    ex._adapters = {"calculator": A()}
    intent = mock.Mock(adapter="calculator", action="calculate", target="calculate",
                       message="12 times 8", message_required_but_missing=False)
    with mock.patch.object(UIExecutor, "_invoke_adapter_action", staticmethod(lambda ad, i: ad.calculate(message=i.message))):
        r = ex._execute_intent_inner(intent)
    assert r.ok and r.metadata["report"].endswith("Calculator shows the same.")


def test_unchecked_action_is_not_ok_and_is_audited_unverified():   # review F5
    from AgentCore.ui_executor import UIExecutor

    class A:
        last_report = ""

        def supports(self, action):
            return True

    ex = UIExecutor.__new__(UIExecutor)
    ex._adapters = {"explorer": A()}
    intent = mock.Mock(adapter="explorer", action="open_app", target="explorer", message="",
                       message_required_but_missing=False, source_text="open explorer")
    with mock.patch.object(UIExecutor, "_invoke_adapter_action", staticmethod(lambda ad, i: True)):
        r = ex._execute_intent_inner(intent)
    assert r.ok and r.metadata["verified"] is None
    seen = {}
    with mock.patch("AgentCore.audit_trail.emit_clinical_action",
                    side_effect=lambda **k: seen.update(k) or mock.Mock(ok=True)):
        ex._emit_audit_for_intent(intent, r)
    assert seen["outcome_status"] == "unverified"


# D41: phantom words and false wake-ups on a silent microphone
def test_stt_ignores_silence_and_lone_fillers():
    from WakeService.local_stt import is_real_speech
    assert not is_real_speech("the", 0.5)
    assert not is_real_speech("open notepad", 0.001)
    assert is_real_speech("open notepad", 0.3)


def test_wake_word_needs_real_sound():
    import time as _t
    from WakeService.wake_detector import WakeDetector
    w = WakeDetector.__new__(WakeDetector)
    w._WAKE_FIRE_COOLDOWN_S, w._last_fire_time, w._LOUD_WINDOW_S = 1.5, 0.0, 2.0
    w.callback = None
    w._last_loud_time = 0.0
    w._listen_thread, w._stop_event, w.is_listening = None, __import__("threading").Event(), False
    assert w._try_fire() is False            # silence: the recogniser alone doesn't count
    w._last_loud_time = _t.time()
    assert w._try_fire() is True


def test_held_reminder_is_spoken_after_max_hold(tmp_path):        # review R1
    from datetime import datetime, timedelta
    from AgentCore.skills.reminders import ReminderScheduler, ReminderStore
    store = ReminderStore(tmp_path / "r.json")
    store.add("reminder", datetime(2026, 12, 22, 6, 0), "check the drip")
    now = [datetime(2026, 12, 22, 6, 0)]
    said = []
    s = ReminderScheduler(said.append, store, clock=lambda: now[0], can_speak=lambda: False, max_hold_s=300)
    assert s.tick() == []
    now[0] += timedelta(minutes=6)
    assert len(s.tick()) == 1 and said[0].startswith("Missed reminder")


# Review B1: the browser connector no longer types; it opens and checks
@pytest.mark.parametrize("said,url", [
    ("go to wikipedia.org in chrome", "https://wikipedia.org"),
    ("navigate to https://nmc.org.in in chrome", "https://nmc.org.in"),
    ("search chrome for sepsis guidelines", "https://www.google.com/search?q=sepsis%20guidelines"),
    ("search chrome for a & b", "https://www.google.com/search?q=a%20%26%20b"),
])
def test_browser_opens_the_right_url_without_typing(said, url):
    from platform_adapters.browser_adapter import BrowserAdapter
    i = CommandRouter().resolve(said)
    b = WebBackend()
    a = BrowserAdapter(logger=Log(), backend=b)
    with mock.patch.object(verify, "wait_for_active_page", return_value="page"), \
            mock.patch.object(verify, "active_title", return_value=""):
        assert a.send_message(i.target, i.message) is True
    assert b.urls == [url] and b.typed == [] and b.keys == []


def test_browser_empty_search_is_refused():
    from platform_adapters.browser_adapter import BrowserAdapter
    b = WebBackend()
    a = BrowserAdapter(logger=Log(), backend=b)
    assert a.send_message("chrome", "") is False and b.urls == []


def test_page_opened_but_not_in_front_is_unverified_not_failed():      # review M1
    a = YouTubeAdapter(logger=Log(), backend=WebBackend())
    with mock.patch.object(verify, "wait_for_active_page", return_value=""), \
            mock.patch.object(verify, "active_title", return_value="Untitled - Notepad"), \
            mock.patch.object(verify, "window_titles", return_value=["YouTube - Google Chrome", "Untitled - Notepad"]):
        assert a.open_url_verified("https://www.youtube.com") is True
    assert "isn't the window in front" in a.last_report and a.last_verified is None


def test_old_page_does_not_count_as_new():                            # review M2
    from platform_adapters.google_adapter import GoogleAdapter
    a = GoogleAdapter(logger=Log(), backend=WebBackend())
    calls = {}

    def wait(pattern, timeout=20, exclude=None, **k):
        calls["exclude"], calls["pattern"] = exclude, pattern
        return ""
    with mock.patch.object(verify, "wait_for_active_page", side_effect=wait), \
            mock.patch.object(verify, "active_title", return_value="sepsis - Google Search - Google Chrome"), \
            mock.patch.object(verify, "window_titles", return_value=["sepsis - Google Search - Google Chrome"]):
        assert a.send_message("google", "sepsis") is True
    assert calls["exclude"] == "sepsis - Google Search"
    assert calls["pattern"] == r"^sepsis - Google Search$"
    assert "same as before" in a.last_report and a.last_verified is None


def test_wait_for_active_page_skips_excluded_title():
    with mock.patch.object(verify, "active_title", return_value="X - YouTube - Google Chrome"), \
            mock.patch("platform_adapters.verify.time.sleep"):
        assert verify.wait_for_active_page(r"YouTube$", timeout=0, exclude="X - YouTube") == ""
        assert verify.wait_for_active_page(r"YouTube$", timeout=0) == "X - YouTube"


# Re-review: "go to <site>" must see a real web page, in a browser window
@pytest.mark.parametrize("active,ok", [
    ("Untitled - Notepad", False),
    ("wikipedia.org - Google Chrome", False),               # Chrome's error page title
    ("This site can't be reached - Google Chrome", False),
    ("New Tab - Google Chrome", False),
    ("Wikipedia, the free encyclopedia - Google Chrome", True),
])
def test_go_to_site_needs_a_real_browser_page(active, ok):
    from platform_adapters.browser_adapter import BrowserAdapter
    b = WebBackend()
    a = BrowserAdapter(logger=Log(), backend=b)
    seq = iter(["", active] + [active] * 200)
    with mock.patch.object(verify, "active_title", side_effect=lambda: next(seq)), \
            mock.patch.object(verify, "window_titles", return_value=[active]), \
            mock.patch("platform_adapters.verify.time.sleep"), \
            mock.patch("platform_adapters.verify.time.time", side_effect=iter(range(0, 10**6, 30))):
        a.send_message("wikipedia.org", "")
    assert (a.last_verified is True) is ok


def test_router_payload_only_for_send_actions():
    r = CommandRouter()
    assert r.resolve("open notepad for my notes").message == ""
    assert r.resolve("search chrome for sepsis guidelines").message == "sepsis guidelines"


def test_google_slightly_different_query_is_unverified_not_failed():
    from platform_adapters.google_adapter import GoogleAdapter
    a = GoogleAdapter(logger=Log(), backend=WebBackend())
    with mock.patch.object(verify, "wait_for_active_page", return_value=""), \
            mock.patch.object(verify, "active_title", side_effect=["", "sepsis  guideline - Google Search - Google Chrome",
                                                                   "sepsis  guideline - Google Search - Google Chrome"]), \
            mock.patch.object(verify, "window_titles", return_value=["sepsis  guideline - Google Search - Google Chrome"]):
        assert a.send_message("google", "sepsis guidelines") is True
    assert a.last_verified is None and "isn't exactly what I expected" in a.last_report
