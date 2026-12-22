"""Phase 6 (v3.25): JARVIS must not say "done" unless it checked.
Each test is one of the failures seen in the recorded live run
(run 50983551661, 2026-12-22)."""
from unittest import mock

import pytest

from AgentCore.command_router import CommandRouter
from platform_adapters import verify
from platform_adapters.calculator_adapter import CalculatorAdapter, _normalize_expression, evaluate
from platform_adapters.text_editor_adapter import TextEditorAdapter
from platform_adapters.youtube_adapter import YouTubeAdapter, first_video_id


class Log:
    def info(self, *a, **k):
        pass


class Backend:
    def __init__(self):
        self.typed, self.keys, self.commands = [], [], []

    def activate_window(self, title, exclude_process_names=None):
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


def _editor(seen, platform="win32"):
    b = Backend()
    a = TextEditorAdapter(logger=Log(), backend=b)
    p = [mock.patch("platform_adapters.text_editor_adapter.sys.platform", platform),
         mock.patch.object(verify, "wait_for_title", return_value="Untitled - Notepad"),
         mock.patch.object(verify, "window_text", return_value=seen),
         mock.patch("platform_adapters.text_editor_adapter.time.sleep")]
    return a, b, p


def run_with(patches, fn):
    for p in patches:
        p.start()
    try:
        return fn()
    finally:
        for p in patches:
            p.stop()


def test_notepad_success_only_when_text_is_on_screen():
    a, b, p = _editor("Untitled - Notepad\npatient in bed four is stable\n")
    assert run_with(p, lambda: a.send_message("notepad", "patient in bed four is stable")) is True
    assert a.last_report.startswith("Typed in Notepad")


def test_notepad_half_typed_is_a_failure():
    a, b, p = _editor("Untitled - Notepad\npatient\n")
    assert run_with(p, lambda: a.send_message("notepad", "patient in bed four is stable")) is False
    assert "doesn't show it" in a.last_report


def test_notepad_unreadable_screen_says_so():
    a, b, p = _editor(None)
    assert run_with(p, lambda: a.send_message("notepad", "x y")) is True
    assert "couldn't read Notepad back" in a.last_report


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


def _calc(display):
    b = Backend()
    a = CalculatorAdapter(logger=Log(), backend=b)
    with mock.patch("sys.platform", "win32"), \
            mock.patch.object(verify, "wait_for_title", return_value="Calculator"), \
            mock.patch.object(verify, "window_text", return_value=display), \
            mock.patch("platform_adapters.calculator_adapter.time.sleep"):
        ok = a.calculate(message="twelve times eight")
    return ok, a, b


def test_calculator_confirms_display():
    ok, a, b = _calc("Calculator\nDisplay is 96")
    assert ok and b.typed == ["12*8"] and a.last_report == "twelve times eight is 96. Calculator shows the same."


def test_calculator_wrong_display_is_a_failure():
    ok, a, _ = _calc("Calculator\n0")
    assert not ok and "should be 96" in a.last_report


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
            mock.patch.object(verify, "wait_for_title", side_effect=lambda *x, **k: next(titles)), \
            mock.patch("platform_adapters.youtube_adapter.time.sleep"):
        assert a.play(message="lofi music") is True
    opened.assert_called_with("https://www.youtube.com/watch?v=dQw4w9WgXcQ")
    assert a.last_report == "Playing on YouTube: Lofi Girl - beats to relax."


# D36/D37 -- web pages: open directly in Chrome, confirm the page title
def test_page_open_failure_is_reported():
    b = Backend()
    a = YouTubeAdapter(logger=Log(), backend=b)
    b.activate_window = lambda *x, **k: False
    with mock.patch.object(verify, "wait_for_title", return_value=""):
        assert a.open_url_verified("https://www.youtube.com") is False
    assert b.commands == ['start "" chrome "https://www.youtube.com"']
    assert "no YouTube window appeared" in a.last_report


def test_page_open_success_names_the_page():
    a = YouTubeAdapter(logger=Log(), backend=Backend())
    with mock.patch.object(verify, "wait_for_title", return_value="YouTube"):
        assert a.open_url_verified("https://www.youtube.com") is True
    assert a.last_report == "YouTube is open: YouTube."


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
