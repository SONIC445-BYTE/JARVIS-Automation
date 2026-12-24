"""
"Show me once": JARVIS can't find a button by the name it was given, so the person
clicks on it, once, and JARVIS remembers which button is meant (blueprint, JVMA,
the one piece that can be built by itself).

What is remembered is a NAME, not a place: in this program, "reports" is the button
"Rpt". The next time the button is found by that name like any other, asked about, and
pressed by its own action. So the rules of any_app.py stay as they are, and a window
that looks different tomorrow is no problem.

JARVIS looks only after a yes, for one click, for at most SECONDS, and only at a click
inside that app. It keeps no picture, no place and no window title. Rows of lists and
trees are never remembered, because a row can be a patient's name.
"""
from __future__ import annotations

import time
from typing import Callable, Optional, Tuple

from platform_adapters import any_app as ui

SECONDS = 15.0
#: Fixed parts of a program. Never ListItem, TreeItem or Hyperlink.
KEEPABLE = ("Button", "MenuItem", "TabItem", "SplitButton", "CheckBox", "RadioButton")
_TYPES = {50000: "Button", 50011: "MenuItem", 50019: "TabItem", 50031: "SplitButton", 50002: "CheckBox", 50013: "RadioButton",
          50007: "ListItem", 50024: "TreeItem", 50005: "Hyperlink", 50032: "Window", 50004: "Edit"}


def _mouse():
    """(was the left button down since the last look, where is the pointer) on Windows."""
    import ctypes
    from ctypes import wintypes
    user = ctypes.windll.user32
    # With the buttons swapped, the "left" click is the right button for Windows.
    key = 0x02 if user.GetSystemMetrics(23) else 0x01

    def look():
        p = wintypes.POINT()
        user.GetCursorPos(ctypes.byref(p))
        # Bit 15: down now. Bit 0: pressed since the last look. A tap on a touchpad can be
        # shorter than the time between two looks (missed in live run 51527712726).
        return bool(user.GetAsyncKeyState(key) & 0x8001), (p.x, p.y)
    return look


def _under(point) -> Optional[Tuple[str, str, int]]:
    """(type, name, process) of what is under the pointer: the thing itself, or the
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
            here = (kind, el.CurrentName or "", el.CurrentProcessId)
            first = first or here
            if kind in KEEPABLE or kind in ("ListItem", "TreeItem", "Hyperlink", "Edit"):
                return here
            el = uia.iuia.ControlViewWalker.GetParentElement(el)
        return first
    except Exception:
        return None


def watch(window, app: str, look: Optional[Callable] = None, under: Callable = _under, seconds: float = SECONDS) -> Tuple[str, str]:
    """(name of the button that was clicked, problem). Waits for one click."""
    try:
        look = look or _mouse()
        mine = window.element_info.process_id
    except Exception:
        return "", "I can't watch for a click on this PC."
    end, was_down = time.monotonic() + seconds, True  # a button still held from before isn't the click
    while time.monotonic() < end:
        down, point = look()
        if down and not was_down:
            return _judge(under(point), mine, window, app)
        was_down = down
        time.sleep(0.01)
    return "", f"I didn't see a click in {app}."


def _judge(hit, mine: int, window, app: str) -> Tuple[str, str]:
    if hit is None:
        return "", "I couldn't see what is there."
    kind, name, process = hit
    if process != mine:
        return "", f"That click wasn't in {app}."
    if kind in ("ListItem", "TreeItem", "Hyperlink"):
        return "", "That is a row or a link, and it can hold a patient's name, so I don't remember it."
    if kind not in KEEPABLE or kind == "TabItem" and ui.process_name(window) in ui._BROWSERS:
        return "", "That isn't a button for me, so I can't remember it."
    name = name.strip()
    if not ui.clean(name) or len(name) > 40:
        return "", f"{app} doesn't tell me a name for that button, so I can't find it again."
    if ui._for_a_person(name) or ui._HUMAN_WINDOW.search(ui._plain(ui._name(window))):
        return "", ui._REFUSED
    return name, ""
