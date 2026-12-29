"""File Explorer: open a folder window, close a folder window.

Its windows carry the folder's name ("Documents"), not "File Explorer", and the
same program also draws the desktop and the taskbar. So folder windows are found
by the kind of window Windows gives them (CabinetWClass), never by title.
"""
from __future__ import annotations

import os
import time
from typing import Any, Dict, List, Optional

from .adapter_base import ActionSpec, AdapterBase, REQUIRES_BUILTIN
from .gui_backend import GUIBackend
from AgentCore import halt

_WM_CLOSE = 0x0010


def folder_windows() -> Optional[List[int]]:
    """Open folder windows, front one first. None if Windows won't say."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        kind = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        found: List[int] = []

        def look(hwnd, _):
            name = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(wintypes.HWND(hwnd), name, 64)
            if name.value == "CabinetWClass" and user32.IsWindowVisible(wintypes.HWND(hwnd)):
                found.append(int(hwnd))
            return True
        return found if user32.EnumWindows(kind(look), 0) else None
    except (AttributeError, OSError, ImportError, ValueError):
        return None


def front_window() -> int:
    import ctypes
    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    return int(user32.GetForegroundWindow() or 0)


def ask_to_close(hwnd: int) -> bool:
    import ctypes
    from ctypes import wintypes
    halt.check()
    return bool(ctypes.WinDLL("user32").PostMessageW(wintypes.HWND(hwnd), _WM_CLOSE, 0, 0))


class ExplorerAdapter(AdapterBase):
    WINDOW_TITLE = "File Explorer"
    PROGRAMS = ("explorer.exe",)
    PLATFORM_ALIASES = ["file explorer", "explorer"]
    INSTALL_REQUIREMENT = REQUIRES_BUILTIN
    ACTIONS = [
        ActionSpec("open_app", verbs=["open", "launch", "start"]),
        ActionSpec("close_app", verbs=["close", "quit", "exit"]),
    ]

    def __init__(self, logger, dry_run: bool = False, backend: GUIBackend = None):
        super().__init__(logger=logger, dry_run=dry_run)
        self.backend = backend or GUIBackend()

    def open_app(self) -> bool:
        path = "C:\\"
        self.log_action("open_app", {"path": path, "dry_run": self.dry_run})
        if self.dry_run:
            return True
        before = folder_windows()
        halt.check()
        try:
            os.startfile(path)
        except (AttributeError, OSError):
            return self.outcome("I couldn't start File Explorer.", False)
        for _ in range(70):  # its first start took more than 9 seconds (live run 51112409624)
            time.sleep(0.3)
            now = folder_windows()
            if before is None or now is None:
                break
            if set(now) - set(before) or (now and front_window() in now):
                return self.outcome("File Explorer is open.", True)
        return self.outcome("I asked Windows to open File Explorer, but I couldn't see it.", None)

    def close_app(self) -> bool:
        self.log_action("close_app", {"dry_run": self.dry_run})
        if self.dry_run:
            return True
        windows = folder_windows()
        if windows is None:
            return self.outcome("I can't see which folder windows are open, so I didn't close anything.", False)
        if not windows:
            return self.outcome("No File Explorer window is open.", False)
        front = front_window()
        if front in windows:
            target = front
        elif len(windows) == 1:
            target = windows[0]
        else:
            return self.outcome(f"{len(windows)} folder windows are open. Click the one you mean, then ask me again.", False)
        if not ask_to_close(target):
            return self.outcome("Windows didn't let me close File Explorer.", False)
        for _ in range(20):
            time.sleep(0.25)
            now = folder_windows()
            if now is not None and target not in now:
                return self.outcome("File Explorer is closed." if not now else
                                    "I closed that folder window. Others are still open.", True)
        return self.outcome("File Explorer is still open. It may be asking you something.", False)

    def send_message(self, target: str, message: str) -> bool:
        raise NotImplementedError("Explorer has no messaging concept")

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        return []  # not applicable; not declared in ACTIONS
