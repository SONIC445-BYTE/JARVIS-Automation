"""Review K1-K3 (22 Dec 2026): a window's title is only words. "eGFR Calculator -
Google Chrome" is not Calculator, "close google" is not all of Chrome, and
"Play voice message" is not Spotify's Play button."""
from types import SimpleNamespace
from unittest import mock

import pytest

from platform_adapters import any_app, verify
from platform_adapters.calculator_adapter import CalculatorAdapter
from platform_adapters.gui_backend import GUIBackend
from platform_adapters.registry import create_default_adapters
from platform_adapters.spotify_adapter import SpotifyAdapter

ADAPTERS = create_default_adapters(logger=mock.Mock(), dry_run=False)
SITES = ["google", "amazon", "twitter", "youtube", "spotify", "gmail_browser"]


class Window:
    def __init__(self, title, program):
        self.title, self.program, self.closed = title, program, False

    def activate(self):
        pass
    minimize = restore = activate

    def close(self):
        self.closed = True


def _backend(*windows, front=0):
    b = GUIBackend()
    b.pyautogui = mock.Mock()
    b.pyautogui.getWindowsWithTitle.side_effect = lambda t: [w for w in windows if t.lower() in w.title.lower()]
    b.pyautogui.getActiveWindow.return_value = windows[front]
    b._window_process_in = lambda w, names: w.program in names
    b.hotkey = mock.Mock()
    return b


@pytest.mark.parametrize("key,window", [
    ("calculator", Window("eGFR Calculator - Google Chrome", "chrome.exe")),
    ("text_editor", Window("new 1 - Notepad++", "notepad++.exe")),
    ("text_editor", Window("Notepad tips - Google Chrome", "chrome.exe")),
    ("browser", Window("Chrome shortcuts.docx - Word", "winword.exe")),
    ("explorer", Window("File Explorer help - Google Chrome", "chrome.exe")),
])
def test_a_window_of_another_program_is_never_closed(key, window):
    a = ADAPTERS[key]
    b = _backend(window)
    with mock.patch("platform_adapters.gui_backend.os", mock.MagicMock()) as fake_os, mock.patch("time.sleep"), \
            mock.patch("sys.platform", "win32"):
        fake_os.name = "nt"
        assert b.close_window(a.WINDOW_TITLE, programs=a.PROGRAMS) is False
    assert not window.closed
    b.hotkey.assert_not_called()


def test_the_right_program_is_closed_even_beside_a_lookalike():
    page, real = Window("eGFR Calculator - Google Chrome", "chrome.exe"), Window("Calculator", "applicationframehost.exe")
    b = _backend(page, real, front=1)
    with mock.patch("platform_adapters.gui_backend.os", mock.MagicMock()) as fake_os, mock.patch("time.sleep"), \
            mock.patch("sys.platform", "win32"):
        fake_os.name = "nt"
        assert b.close_window("Calculator", programs=CalculatorAdapter.PROGRAMS) is True
    assert real.closed and not page.closed


@pytest.mark.parametrize("key", ["calculator", "text_editor", "browser", "explorer"])
def test_every_program_connector_names_its_program(key):
    assert ADAPTERS[key].PROGRAMS


# ---- sites: one tab, never the window
def _site(key, titles, front="chrome"):
    a = ADAPTERS[key]
    a.backend = mock.Mock()
    seen = iter(titles)
    last = [titles[-1]]
    with mock.patch.object(verify, "active_title", side_effect=lambda: next(seen, last[0])), \
            mock.patch.object(verify, "front_process", return_value=front), mock.patch("time.sleep"):
        return a, a.close_app()


GOOGLE = "dengue - Google Search - Google Chrome"


def test_close_google_closes_one_tab_not_chrome():
    a, ok = _site("google", [GOOGLE, GOOGLE, "Asha's record - Google Chrome"])
    assert ok is True and a.last_verified is True
    a.backend.hotkey.assert_called_once_with("ctrl", "w")
    a.backend.close_window.assert_not_called()


@pytest.mark.parametrize("key", SITES)
@pytest.mark.parametrize("title,front", [
    ("Patient list - Google Chrome", "chrome"), ("amazon invoice.xlsx - Excel", "excel"),
    ("Google notes - Word", "winword"), ("New Tab - Google Chrome", "chrome"), ("", ""),
])
def test_a_site_that_is_not_the_tab_in_front_closes_nothing(key, title, front):
    a, ok = _site(key, [title], front)
    assert ok is False and "didn't close anything" in a.last_report
    a.backend.hotkey.assert_not_called()
    a.backend.close_window.assert_not_called()


def test_no_key_if_the_tab_changes_just_before():
    a, ok = _site("google", [GOOGLE, "Asha's record - Google Chrome"])
    assert ok is False
    a.backend.hotkey.assert_not_called()


# ---- Calculator types only into Calculator
def _calc(display=0.0, fronts=(("Calculator", "applicationframehost"),) * 9):
    a = CalculatorAdapter(logger=mock.Mock(), backend=mock.Mock())
    a.open_app = lambda: True
    a.backend.activate_window.return_value = True
    f = iter(fronts)
    now = [None]

    def title():
        now[0] = next(f)
        return now[0][0]
    with mock.patch.object(verify, "calculator_display", return_value=display), \
            mock.patch.object(verify, "active_title", side_effect=title), \
            mock.patch.object(verify, "front_process", side_effect=lambda: now[0][1]), \
            mock.patch("sys.platform", "win32"), mock.patch("time.sleep"):
        return a, a.calculate("", "12 * 8")


def test_a_web_page_called_calculator_gets_no_keys():
    a, ok = _calc(fronts=[("eGFR Calculator - Google Chrome", "chrome")] * 3)
    assert ok is False and "96" in a.last_report
    a.backend.type_text.assert_not_called()
    a.backend.press.assert_not_called()


def test_no_keys_when_the_display_cannot_be_read():
    a, ok = _calc(display=None)
    assert ok is False and "can't read Calculator's display" in a.last_report
    a.backend.type_text.assert_not_called()


def test_no_enter_if_something_else_comes_to_the_front():
    a, ok = _calc(fronts=[("Calculator", "applicationframehost"), ("mom", "whatsapp")])
    assert ok is False
    assert [c.args for c in a.backend.press.call_args_list] == [("escape",)]


# ---- Spotify
def _play(title, front, button=object(), ok=True):
    a = SpotifyAdapter(logger=mock.Mock(), backend=mock.Mock())
    with mock.patch.object(a, "_navigate", return_value=True), mock.patch("time.sleep"), \
            mock.patch.object(verify, "active_title", return_value=title), \
            mock.patch.object(verify, "front_process", return_value=front), \
            mock.patch.object(any_app, "aim", return_value=(button, "")) as aim, \
            mock.patch.object(any_app, "press", return_value=SimpleNamespace(ok=ok)) as press:
        done = a.play(message="lofi")
    a.backend.click.assert_not_called()
    return a, done, aim, press


def test_spotify_play_presses_one_exact_button_without_the_mouse():
    a, done, aim, press = _play("Search for lofi | Spotify - Google Chrome", "chrome")
    assert done is True and a.last_verified is None
    assert aim.call_args.args[:2] == ("chrome", "Play")
    press.assert_called_once()


@pytest.mark.parametrize("title,front", [("mom - WhatsApp", "whatsapp"), ("Settings", "applicationframehost"),
                                         ("Patient list - Google Chrome", "chrome")])
def test_spotify_play_touches_nothing_elsewhere(title, front):
    a, done, aim, press = _play(title, front)
    assert done is False and "didn't press Play" in a.last_report
    aim.assert_not_called()
    press.assert_not_called()


def test_spotify_says_so_when_it_cannot_tell_the_buttons_apart():
    a, done, _, press = _play("Spotify - Google Chrome", "chrome", button=None)
    assert done is False and "please press it" in a.last_report
    press.assert_not_called()
