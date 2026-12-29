"""Notepad's own text box, addressed directly.

Keys go to whatever window is in front at that instant. On Windows 11 a note
was typed only in part while another window came to the front, and the rest went
there (live run 51112409624). These messages go to one box and can't land
anywhere else. They also carry Hindi and Bengali, which the keyboard route can't.
"""
from __future__ import annotations

from typing import List, Optional, Tuple
from AgentCore import halt

_BOXES = ("Edit", "RichEditD2DPT")  # Windows 10 and Server; Windows 11
_WM_GETTEXT, _WM_GETTEXTLENGTH, _EM_SETSEL, _EM_REPLACESEL = 0x000D, 0x000E, 0x00B1, 0x00C2
_END = 0x7FFFFFFF
_ABORT_IF_HUNG = 0x0002


def _user32():
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32", use_last_error=True)
    u.SendMessageTimeoutW.argtypes = [wintypes.HWND, wintypes.UINT, ctypes.c_size_t, ctypes.c_void_p, wintypes.UINT,
                                      wintypes.UINT, ctypes.POINTER(ctypes.c_size_t)]
    u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    u.GetForegroundWindow.restype = wintypes.HWND
    return u


def _windows(parent: int = 0) -> List[Tuple[int, str]]:
    """Visible windows (or everything visible inside `parent`): (handle, kind)."""
    import ctypes
    from ctypes import wintypes
    u, found = _user32(), []

    def look(hwnd, _):
        if u.IsWindowVisible(wintypes.HWND(hwnd)):
            name = ctypes.create_unicode_buffer(64)
            u.GetClassNameW(wintypes.HWND(hwnd), name, 64)
            found.append((int(hwnd), name.value))
        return True
    call = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)(look)
    if parent:
        u.EnumChildWindows(wintypes.HWND(parent), call, 0)
    else:
        u.EnumWindows(call, 0)
    return found


def _is_notepad(hwnd: int) -> bool:
    import ctypes
    from ctypes import wintypes
    import psutil
    pid = wintypes.DWORD()
    _user32().GetWindowThreadProcessId(wintypes.HWND(hwnd), ctypes.byref(pid))
    try:
        return psutil.Process(pid.value).name().lower() == "notepad.exe"
    except psutil.Error:
        return False


def _front() -> int:
    return int(_user32().GetForegroundWindow() or 0)


NOT_RUNNING = "I can't find Notepad's window."
NO_ONE_BOX = "I can't tell which box in Notepad holds the text."  # also just after it opens: no box yet


def find() -> Tuple[Optional[int], str]:
    """(the text box, "") or (None, why not). The Notepad in front, or the only one."""
    try:
        notepads = [h for h, kind in _windows() if kind == "Notepad" and _is_notepad(h)]
        front = _front()
        if front in notepads:
            window = front
        elif len(notepads) == 1:
            window = notepads[0]
        elif notepads:
            return None, f"{len(notepads)} Notepad windows are open. Click the one you mean, then ask me again."
        else:
            return None, NOT_RUNNING
        boxes = [h for h, kind in _windows(window) if kind in _BOXES]
    except (AttributeError, OSError, ImportError, ValueError):
        return None, "I can't read the screen on this PC."
    if len(boxes) != 1:
        return None, NO_ONE_BOX
    return boxes[0], ""


def _window_of(box: int) -> int:
    from ctypes import wintypes
    u = _user32()
    u.GetAncestor.restype = wintypes.HWND
    return int(u.GetAncestor(wintypes.HWND(box), 2) or 0)


def is_in_front(box: int) -> bool:
    return _window_of(box) == _front()


def note_name(box: int) -> str:
    """The open note's file name, or "" for a note never saved."""
    import ctypes
    from ctypes import wintypes
    title = ctypes.create_unicode_buffer(300)
    _user32().GetWindowTextW(wintypes.HWND(_window_of(box)), title, 300)
    name = title.value.lstrip("*").rsplit(" - Notepad", 1)[0].strip()
    return "" if name.lower() == "untitled" else name


def _send(box: int, message: int, wparam: int, lparam) -> Optional[int]:
    """The box's answer, or None if it didn't answer."""
    import ctypes
    from ctypes import wintypes
    answer = ctypes.c_size_t()
    ok = _user32().SendMessageTimeoutW(wintypes.HWND(box), message, wparam, lparam, _ABORT_IF_HUNG, 3000,
                                       ctypes.byref(answer))
    return answer.value if ok else None


def read(box: int) -> Optional[str]:
    import ctypes
    size = _send(box, _WM_GETTEXTLENGTH, 0, None)
    if size is None:
        return None
    text = ctypes.create_unicode_buffer(size + 1)
    return None if _send(box, _WM_GETTEXT, size + 1, text) is None else text.value


def add_at_end(box: int, text: str) -> bool:
    """Never replaces anything: the selection is moved to the end first. False:
    the box didn't take it (or didn't answer, so read it back)."""
    import ctypes
    halt.check()
    if _send(box, _EM_SETSEL, _END, ctypes.c_void_p(_END)) is None:
        return False
    return _send(box, _EM_REPLACESEL, 1, ctypes.create_unicode_buffer(text)) is not None
