from __future__ import annotations

import os
import subprocess
import sys
import time
from typing import Iterable, Optional

from AgentCore import halt


def _optional_import(name: str):
    try:
        return __import__(name)
    except Exception:
        return None


class GUIBackend:
    def __init__(self):
        self.pyautogui = _optional_import("pyautogui")
        self.keyboard = _optional_import("keyboard") if os.name == "nt" else None

    def activate_window(self, title: str, exclude_process_names: Optional[Iterable[str]] = None,
                        programs: Optional[Iterable[str]] = None, exact: bool = False) -> bool:
        """
        D12: pyautogui.getWindowsWithTitle() does substring matching, and
        several adapters (amazon, google, gmail, youtube, twitter, ...)
        deliberately rely on that to find their tab among browser
        windows -- exclude_process_names defaults to None so none of
        that changes. It exists for the opposite case: a *desktop* app
        adapter (whatsapp_desktop, telegram_desktop) whose WINDOW_TITLE
        happens to collide with a browser tab title for the same web
        service (confirmed live: "WhatsApp" matched a Chrome window
        titled "WhatsApp Web", not the native app -- Get-Process
        confirmed chrome.exe, Get-AppxPackage confirmed no real WhatsApp
        Desktop package was even installed). Callers that need this pass
        the set of process names to skip; if process identity can't be
        determined (pywin32/psutil unavailable), this fails open --
        doesn't exclude -- rather than making desktop adapters *more*
        broken when the introspection isn't available.
        """
        halt.check()
        if self.pyautogui and hasattr(self.pyautogui, "getWindowsWithTitle"):
            windows = self.pyautogui.getWindowsWithTitle(title)
            if exclude_process_names:
                exclude = {p.lower() for p in exclude_process_names}
                windows = [w for w in windows if not self._window_process_in(w, exclude)]
            if programs:
                # A title is only words: "eGFR Calculator - Google Chrome" is not
                # Calculator (review K1, K2). Unknown program: not a match.
                wanted = {p.lower() for p in programs}
                windows = [w for w in windows if self._window_process_in(w, wanted)]
            if exact:  # every Store app has the same program: "Loan Calculator" (review R2)
                windows = [w for w in windows if (w.title or "").strip().lower() == title.lower()]
            if windows:
                return self._bring_to_front(windows[0], title) and self._front_is(
                    title, exclude_process_names, programs, exact=exact)
        if sys.platform.startswith("linux"):
            return subprocess.call(["xdotool", "search", "--name", title, "windowactivate"]) == 0
        return False

    def _front_is(self, title: str, exclude=None, programs=None, window=None, exact=False) -> bool:
        """Is the window in front the right one, by title AND by program?"""
        try:
            window = window or self.pyautogui.getActiveWindow()
            if window is None or title.lower() not in (window.title or "").lower():
                return False
            if exact and (window.title or "").strip().lower() != title.lower():
                return False
            if exclude and self._window_process_in(window, {p.lower() for p in exclude}):
                return False
            return not programs or self._window_process_in(window, {p.lower() for p in programs})
        except Exception:
            return False

    def _bring_to_front(self, window, title: str) -> bool:
        """Live-run D37: pygetwindow's activate() raises "Error code from
        Windows: 0 - The operation completed successfully" when Windows
        refuses to hand over focus, and that text was spoken to the user.
        Try once more the usual way (minimise, restore), then check which
        window really has focus instead of assuming."""
        for attempt in range(2):
            try:
                if attempt == 1:
                    window.minimize()
                    time.sleep(0.15)
                    window.restore()
                window.activate()
            except Exception:
                pass
            time.sleep(0.25)
            try:
                active = self.pyautogui.getActiveWindow()
                if active is not None and title.lower() in (active.title or "").lower():
                    return True
            except Exception:
                return False  # review F4: unsure means NOT focused; callers must not type
        return False

    def open_url_in_chrome(self, url: str) -> bool:
        """Open url in Chrome without a shell and without typing anything
        (review F4/L1): the Chrome executable is found the way Windows'
        "start chrome" finds it (App Paths in the registry) and gets the URL
        as a plain argument, so nothing in it can be read as a command or
        a %VARIABLE%."""
        halt.check()
        exe = None
        if os.name == "nt":
            try:
                import winreg
                for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
                    try:
                        with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe") as k:
                            exe = winreg.QueryValue(k, None)
                            break
                    except OSError:
                        continue
            except Exception:
                exe = None
        if not exe:
            import shutil
            exe = shutil.which("chrome") or shutil.which("google-chrome") or shutil.which("chromium")
        if not exe:
            return False
        try:
            subprocess.Popen([exe, url])
            return True
        except Exception:
            return False

    @staticmethod
    def _window_process_in(window, process_names: set) -> bool:
        try:
            import win32process
            import psutil

            hwnd = getattr(window, "_hWnd", None)
            if hwnd is None:
                return False
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
            return psutil.Process(pid).name().lower() in process_names
        except Exception:
            return False

    def hotkey(self, *keys: str) -> None:
        halt.check()
        if self.pyautogui:
            self.pyautogui.hotkey(*keys)
            return
        if self.keyboard and len(keys) >= 2:
            self.keyboard.send("+".join(keys))

    def type_text(self, text: str) -> None:
        for at in range(0, len(text), 20):  # so that a stop ends it in the middle
            halt.check()
            if self.pyautogui:
                self.pyautogui.typewrite(text[at:at + 20])
            elif self.keyboard:
                self.keyboard.write(text[at:at + 20])

    def press(self, key: str) -> None:
        halt.check()
        if key.lower() in ("esc", "escape"):
            with halt.own_escape():
                return self._press(key)
        self._press(key)

    def _press(self, key: str) -> None:
        if self.pyautogui:
            self.pyautogui.press(key)
            return
        if self.keyboard:
            self.keyboard.send(key)

    def click(self, x: int, y: int) -> None:
        halt.check()
        if self.pyautogui:
            self.pyautogui.click(x, y)

    def open_command(self, command) -> bool:
        """A list runs that program directly. Only fixed words may be a string:
        a string goes to the command shell, which would read names in it."""
        halt.check()
        try:
            subprocess.Popen(command, shell=isinstance(command, str))
            return True
        except Exception:
            return False

    def close_window(self, title: str, exclude_process_names: Optional[Iterable[str]] = None,
                     programs: Optional[Iterable[str]] = None, exact: bool = False) -> bool:
        """
        Requires the target window to actually be focused before sending
        a close shortcut. Root cause of the terminal-crash incident:
        close_window() used to fire Alt+F4 unconditionally, with no check
        of what window currently had focus -- if the target app hadn't
        actually gained OS foreground focus yet (e.g. Windows denying a
        newly-launched background process foreground-stealing rights),
        the shortcut landed on whatever *did* have focus instead, which
        was the terminal running this process. Reusing activate_window()
        here rather than inventing a second focus mechanism.

        exclude_process_names forwards to activate_window() (D12) -- a
        desktop adapter calling this to close its own app must not
        activate-then-Alt+F4 the user's unrelated browser window just
        because a tab title happened to collide with WINDOW_TITLE.
        """
        if not self.activate_window(title, exclude_process_names=exclude_process_names, programs=programs,
                                    exact=exact):
            return False
        if os.name == "nt":
            # Ask that exact window to close (WM_CLOSE). Alt+F4 went to whatever
            # had the keyboard, and Windows 11's Notepad ignores it (probe run
            # 51098550532). An app with unsaved text can still ask about it.
            halt.check()
            try:
                window = self.pyautogui.getActiveWindow()
                if not self._front_is(title, exclude_process_names, programs, window, exact):
                    return False
                window.close()
            except Exception:
                return False
        elif sys.platform == "darwin":
            self.hotkey("command", "q")
        else:
            self.hotkey("alt", "f4")
        return True

    def read_visible_text(self) -> str:
        # Window text scraping would be first choice. Keep this lightweight and optional.
        pywinauto = _optional_import("pywinauto")
        if pywinauto and os.name == "nt":
            try:
                app = pywinauto.Application().connect(active_only=True)
                window = app.top_window()
                return window.window_text()
            except Exception:
                pass

        # Accessibility APIs could be integrated here (Quartz/AT-SPI) if available.
        # OCR is last resort.
        pytesseract = _optional_import("pytesseract")
        imagegrab = None
        try:
            from PIL import ImageGrab  # type: ignore

            imagegrab = ImageGrab
        except Exception:
            imagegrab = None
        if pytesseract and imagegrab:
            try:
                image = imagegrab.grab()
                return pytesseract.image_to_string(image)
            except Exception:
                return ""
        return ""
