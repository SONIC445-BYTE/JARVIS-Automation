"""
"Show me once": JARVIS can't find a button by the name it was given, so the person
clicks on it, once, and JARVIS remembers which button is meant (blueprint, JVMA,
the one piece that can be built by itself).

What is remembered is a NAME, not a place: in this program, "reports" is the button
"Rpt". The next time the button is found by that name like any other, asked about, and
pressed by its own action. So the rules of any_app.py stay as they are, and a window
that looks different tomorrow is no problem.

JARVIS watches only after a yes, for one click, for at most SECONDS. That click never
reaches any program, wherever it lands, and neither does the second half of a double
click: showing "Delete" deletes nothing. It keeps no picture, no place and no window
title. Rows of lists and trees, links and tabs are never remembered, because they can be
a patient's name.

Why a hook and not a look at the button every few milliseconds: Windows tells only whether
the button is down *now*, and a click made by a program is shorter than any pause between
two looks (live runs 51527712726 and 51529483929, probe 51528972492).
"""
from __future__ import annotations

import time
from typing import Callable, Optional, Tuple

from AgentCore import halt
from platform_adapters import any_app as ui

SECONDS, HELD = 15.0, 10.0
#: Fixed parts of a program.
KEEPABLE = ("Button", "MenuItem", "SplitButton", "CheckBox", "RadioButton")
_CAN_BE_A_PATIENT = ("ListItem", "TreeItem", "Hyperlink", "TabItem")
_TYPES = {50000: "Button", 50011: "MenuItem", 50019: "TabItem", 50031: "SplitButton", 50002: "CheckBox", 50013: "RadioButton",
          50007: "ListItem", 50024: "TreeItem", 50005: "Hyperlink", 50032: "Window", 50004: "Edit"}


def program(window, app: str) -> str:
    """What a button is remembered under. The frame around Calculator, Settings and other
    apps of that kind is one program for all of them, so there it is the app's name."""
    name = ui.process_name(window)
    return ui.clean(app) if name == "applicationframehost" else name


def _one_click(mine: int, seconds: float, framed: bool = False) -> Optional[Tuple[bool, Tuple[int, int]]]:
    """(was it in the program whose window is `mine`, where), or None if nobody clicked.
    Every left click is taken from the first press until the time for a double click has
    passed after the last letting go. Windows only."""
    import ctypes
    from ctypes import wintypes
    user = ctypes.WinDLL("user32", use_last_error=True)

    class Mouse(ctypes.Structure):
        _fields_ = [("pt", wintypes.POINT), ("data", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]
    kind = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user.SetWindowsHookExW.argtypes, user.SetWindowsHookExW.restype = [ctypes.c_int, kind, ctypes.c_void_p, wintypes.DWORD], ctypes.c_void_p
    user.CallNextHookEx.argtypes, user.CallNextHookEx.restype = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM], ctypes.c_ssize_t
    user.UnhookWindowsHookEx.argtypes = [ctypes.c_void_p]
    user.WindowFromPoint.argtypes, user.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
    user.GetAncestor.argtypes, user.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
    user.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    each = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumChildWindows.argtypes = [wintypes.HWND, each, wintypes.LPARAM]

    def owner(hwnd) -> int:
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return pid.value
    # An open menu and some dialogs are windows of their own, so the program counts too. The
    # frame around Calculator and Settings is one program for both: there it's what is inside.
    inside = {owner(mine)} if not framed else set()
    if framed:
        user.EnumChildWindows(mine, each(lambda child, _: inside.add(owner(child)) or True), 0)
        inside.discard(owner(mine))
    # With the buttons swapped, the person's "left" can arrive as the right one.
    downs, ups = ({0x201, 0x204}, {0x202, 0x205}) if user.GetSystemMetrics(23) else ({0x201}, {0x202})
    double = user.GetDoubleClickTime() / 1000
    got: list = []
    last = {"at": 0.0, "down": False, "first": 0.0}

    @kind
    def on_mouse(code, what, where):
        if code == 0 and (what in downs or what in ups and got):
            if not got:
                pt = ctypes.cast(where, ctypes.POINTER(Mouse))[0].pt
                hwnd = user.WindowFromPoint(pt)
                got.append((user.GetAncestor(hwnd, 2) == mine or user.GetAncestor(hwnd, 3) == mine or owner(hwnd) in inside, (pt.x, pt.y)))
                last["first"] = time.monotonic()
            last.update(at=time.monotonic(), down=what in downs)
            return 1  # taken: no program ever sees it
        return user.CallNextHookEx(None, code, what, where)

    hook = user.SetWindowsHookExW(14, on_mouse, None, 0)
    if not hook:
        raise OSError(ctypes.get_last_error(), "no mouse hook")
    try:
        msg, end = wintypes.MSG(), time.monotonic() + seconds
        while time.monotonic() < end and not halt.asked():
            # Windows calls on_mouse only from inside here, so `end` is worked out after it:
            # a press in the last moment still has its letting go taken.
            while user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                user.TranslateMessage(ctypes.byref(msg))
                user.DispatchMessageW(ctypes.byref(msg))
            if got:  # a held button has HELD seconds; after it a double click may still come
                end = min(last["at"] + (HELD if last["down"] else double), last["first"] + HELD + 2)
            time.sleep(0.002)
    finally:
        user.UnhookWindowsHookEx(hook)
    return got[0] if got else None


def _under(point) -> Optional[Tuple[str, str]]:
    """(type, name) of what is under the pointer: the thing itself, or the
    button around a picture or a word."""
    import ctypes
    from pywinauto.uia_defines import IUIA
    uia = IUIA()
    try:
        el = uia.iuia.ElementFromPoint(ctypes.wintypes.POINT(*point))
        first = None
        for _ in range(4):
            if el is None:
                break
            kind = _TYPES.get(el.CurrentControlType, "")
            here = (kind, el.CurrentName or "")
            first = first or here
            if kind in KEEPABLE or kind in _CAN_BE_A_PATIENT + ("Edit",):
                return here
            el = uia.iuia.ControlViewWalker.GetParentElement(el)
        return first
    except Exception:
        return None


def watch(window, app: str, one_click: Callable = _one_click, under: Callable = _under, seconds: float = SECONDS) -> Tuple[str, str]:
    """(name of the button that was clicked, problem). Waits for one click."""
    try:
        click = one_click(ui._handle(window), seconds, ui.process_name(window) == "applicationframehost")
    except Exception as e:
        print(f"[ShowMe] {type(e).__name__}: {e}")
        return "", "I can't watch for a click on this PC."
    if click is None:
        return "", f"I didn't see a click in {app}."
    inside, point = click
    return _judge(under(point), window, app) if inside else ("", f"That click wasn't in {app}.")


def _judge(hit, window, app: str) -> Tuple[str, str]:
    if hit is None:
        return "", "I couldn't see what is there."
    kind, name = hit
    if kind in _CAN_BE_A_PATIENT:
        return "", "That is a row, a link or a tab, and it can hold a patient's name, so I don't remember it."
    if kind not in KEEPABLE:
        return "", "That isn't a button for me, so I can't remember it."
    whole, name = name, (ui._SHORTCUT.sub("", name) if kind == "MenuItem" else name).strip()
    if not ui.clean(name) or len(name) > 40:
        return "", f"{app} doesn't tell me a name for that button, so I can't find it again."
    if ui._for_a_person(whole) or ui._HUMAN_WINDOW.search(ui._plain(ui._name(window))):
        return "", ui._REFUSED
    return name, ""
