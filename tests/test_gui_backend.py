from unittest import mock
from unittest.mock import MagicMock

import pytest

from platform_adapters.gui_backend import GUIBackend


def _windows_backend(front):
    """A backend that thinks it is on Windows, with this window in front."""
    backend = GUIBackend()
    backend.pyautogui = MagicMock()
    backend.pyautogui.getActiveWindow.return_value = front
    backend.activate_window = MagicMock(return_value=True)
    backend.hotkey = MagicMock()
    return backend


def test_close_window_asks_that_exact_window_and_presses_no_key():
    # Alt+F4 went to whatever had the keyboard; Windows 11's Notepad ignores it.
    front = MagicMock(title="Untitled - Notepad")
    backend = _windows_backend(front)
    with mock.patch("platform_adapters.gui_backend.os", MagicMock(**{"name": "nt"})) as fake_os:
        fake_os.name = "nt"
        assert backend.close_window("Notepad") is True
    front.close.assert_called_once_with()
    backend.hotkey.assert_not_called()
    # D12: forwards exclude_process_names, so a desktop connector can't close
    # an unrelated browser window that shares a title.
    backend.activate_window.assert_called_once_with("Notepad", exclude_process_names=None, programs=None, exact=False)


@pytest.mark.parametrize("front", [None, MagicMock(title="mom - WhatsApp")])
def test_close_window_closes_nothing_if_another_window_took_the_front(front):
    backend = _windows_backend(front)
    with mock.patch("platform_adapters.gui_backend.os", MagicMock()) as fake_os:
        fake_os.name = "nt"
        assert backend.close_window("Notepad") is False
    if front is not None:
        front.close.assert_not_called()
    backend.hotkey.assert_not_called()


def test_close_window_never_closes_an_excluded_browser_window():
    front = MagicMock(title="WhatsApp Web - Google Chrome")
    backend = _windows_backend(front)
    backend._window_process_in = MagicMock(return_value=True)
    with mock.patch("platform_adapters.gui_backend.os", MagicMock()) as fake_os:
        fake_os.name = "nt"
        assert backend.close_window("WhatsApp", exclude_process_names={"chrome.exe"}) is False
    front.close.assert_not_called()


def test_close_window_skips_hotkey_when_target_not_found():
    """
    Regression test for the terminal-crash root cause: close_window()
    used to fire a global Alt+F4 unconditionally, with no check of what
    window currently had OS focus. If the target window can't be found
    or activated, it must return False and must not send any shortcut --
    firing a global close hotkey blind can close an unrelated window
    (e.g. the terminal running this process) instead of the intended
    target.
    """
    backend = GUIBackend()
    backend.activate_window = MagicMock(return_value=False)
    backend.hotkey = MagicMock()

    result = backend.close_window("Notepad")

    assert result is False
    backend.hotkey.assert_not_called()
