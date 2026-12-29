"""Tier 2 of finding things on the screen (blueprint 3.2): by picture, for apps
that don't tell Windows what their buttons are called (older hospital programs,
some remote desktops). Used only after the ordinary way (any_app) found nothing.

"Tier 2: act with verification." So, more careful than tier 1:
  * two readers look at the same picture of the window: the one built into
    Windows, and PaddleOCR's models. Everything they find counts. The name must
    be in exactly ONE place, standing alone ("Save" is not "Save as");
  * the question says that JARVIS only sees a word, not a button;
  * after the yes a new picture must look the same as when the question was
    asked, and the word must still be there. The spot must belong to that window,
    with nothing lying on top;
  * then one click, and another look. A change only around the word itself could
    be the mouse passing over, so it doesn't count as "it worked";
  * never in a browser, never where a password, card or one-time code is asked.

Pictures stay in memory and on this PC. What is read is only compared with the
spoken name, never followed, logged or sent. Not for real patient records yet.
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, List, Optional, Tuple

from platform_adapters import any_app as ui
from platform_adapters.any_app import Outcome
from AgentCore import halt

Piece = Tuple[str, float, float, float, float]  # text, left, top, right, bottom
#: Words of a page that asks for something only the person may give. Not "PIN code"
#: (a postal address), "expiry" (medicines have one) or "verified by" (lab reports).
_SECRETS = re.compile(r"\b(pass ?(?:word|code|key|phrase)s?|[mta]?pin(?! ?codes?\b)|otp|one time|(?:verification|security|access|login|digit|digits|sms) code|verification|"
                      r"cvv|cvc|valid thru|(?:credit|debit|atm|bank) cards?|card (?:number|no|holder)|account (?:number|no)|upi|captcha|not a robot|"
                      r"card expiry|expiry (?:date )?mm|name on (?:the )?card|verified by (?:visa|master ?card|rupay)|pwd(?! ?(?:category|certificate|quota|candidate|status|type|percent|reservation|applicant|patient|person|card))|enter the code|code (?:we|that was) sent|"
                      r"(?:enter|sim|digit|confirm|your)(?: \w+){0,3} pin ?code|pin ?code to confirm|"
                      r"sign in|log in|pay now|proceed to pay|payment|net ?banking)\b", re.I)
#: The same in text whose spaces the reader lost ("Enteryourpassword").
_SECRETS_JOINED = re.compile(r"pass(?:word|code|key|phrase)|onetime|(?:verification|security|access|login|digits?|sms)code|(?:credit|debit|atm|bank)card|card(?:number|no\b|holder)|"
                             r"account(?:number|no\b)|captcha|notarobot|signin\b|cardexpiry|expirymm|nameoncard|verifiedby(?:visa|master|rupay)|^pwd(?! ?(?:category|certificate|quota|candidate|status|type|percent|reservation|applicant|patient|person|card))|pwd$|enterthecode|codewesent|(?:enter|sim|digit|your)pincode|paynow|proceedtopay|netbanking|enter(?:your)?[mta]?pin\b|^[mta]?pin$|^otp|otp$|^cvv|cvv$|^upi|upi$", re.I)


def _asks_a_secret(pieces) -> bool:
    return bool(_SECRETS.search(ui._plain(" ".join(p[0] for p in pieces)))) or any(_SECRETS_JOINED.search(re.sub(r"\W+", "", p[0])) for p in pieces)


class _Helper:
    """The readers run in a program of their own (picture_reader.py): one of them
    can crash the whole program it runs in, and that must never be JARVIS."""

    def __init__(self):
        self._p, self._lock = None, threading.Lock()

    def _start(self):
        self._p = subprocess.Popen([sys.executable, "-m", "platform_adapters.picture_reader"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                   stderr=subprocess.DEVNULL, cwd=Path(__file__).resolve().parent.parent,
                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def read(self, img, wait: float = 40.0) -> List[List[Piece]]:
        """What each reader saw; [] if none of them works."""
        with self._lock:
            for _ in range(2):  # it may have crashed since last time
                if self._p is None or self._p.poll() is not None:
                    self._start()
                late = threading.Timer(wait, self._p.kill)
                late.start()
                try:
                    self._p.stdin.write(b"%d %d\n" % img.shape[:2] + img.tobytes())
                    self._p.stdin.flush()
                    line = self._p.stdout.readline()
                    if line:
                        return [[tuple(x) for x in pieces] for pieces in json.loads(line)]
                except (OSError, ValueError) as e:
                    print(f"[Picture] the reader stopped: {type(e).__name__}")
                finally:
                    late.cancel()
                self._p.kill()
                self._p.wait()
            return []


_helper = _Helper()


def read_all(img) -> List[List[Piece]]:
    return _helper.read(img)


def places(name: str, pieces: List[Piece]) -> List[Tuple[float, float, float, float]]:
    """Every place where exactly these words stand together with nothing close
    beside them. A piece may hold several words; then where a word begins is
    worked out from the letters before it."""
    words = []
    for t, l, top, r, b in pieces:
        for m in re.finditer(r"\w+", t):
            words.append((m.group().lower(), l + (r - l) * m.start() / len(t), top, l + (r - l) * m.end() / len(t), b))
    want, found = re.findall(r"\w+", name.lower()), []
    for w in words:
        joined = w[0] == "".join(want)  # the reader lost the space: "Nextpatient"
        if not want or not (joined or w[0] == want[0]):
            continue
        run, high = [w], w[4] - w[2]
        for nxt in [] if joined else want[1:]:
            near = [x for x in words if x[0] == nxt and abs(x[2] - run[-1][2]) < high and -2 <= x[1] - run[-1][3] < 1.2 * high]
            if not near:
                break
            run.append(min(near, key=lambda x: x[1]))
        if len(run) < len(want) and not joined:
            continue
        beside = [x for x in words if x not in run and abs(x[2] - w[2]) < high * .6
                  and (-2 <= x[1] - run[-1][3] < .7 * high or -2 <= w[1] - x[3] < .7 * high)]
        if not beside:
            found.append((w[1], w[2], run[-1][3], w[4]))
    return found


def _middle(p):
    return (p[0] + p[2]) / 2, (p[1] + p[3]) / 2


def look_for(name: str, per_reader: List[List[Piece]]) -> List[Tuple[float, float, float, float]]:
    """The places all readers together found; two readings of one place are one."""
    out: List[Tuple[float, float, float, float]] = []
    for p in (p for pieces in per_reader for p in places(name, pieces)):
        x, y = _middle(p)
        if not any(abs(x - _middle(q)[0]) < max(12, (q[2] - q[0]) / 2) and abs(y - _middle(q)[1]) < q[3] - q[1] for q in out):
            out.append(p)
    return out


# ---------------------------------------------------------------- the window

def _rect(window):
    """The part one can see, without its rim: through Windows' invisible border, thin
    see-through frame and round corners the desktop shows, and a moved window then
    looked changed (runs 51254109814 and 51257158364)."""
    try:
        import ctypes
        from ctypes import wintypes
        r = wintypes.RECT()
        if ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(ui._handle(window)), 9, ctypes.byref(r), ctypes.sizeof(r)) == 0:
            return r.left + 4, r.top + 4, r.right - 4, r.bottom - 4
    except (AttributeError, OSError, TypeError, ValueError):
        pass
    r = window.rectangle()
    return r.left, r.top, r.right, r.bottom


def _grab(window):
    """A picture of the window as it is on the screen, or None."""
    import mss
    import numpy as np
    with mss.mss() as s:
        l, t, r, b = _rect(window)
        full = s.monitors[0]
        l, t, r, b = max(l, full["left"]), max(t, full["top"]), min(r, full["left"] + full["width"]), min(b, full["top"] + full["height"])
        if r - l < 40 or b - t < 40:
            return None
        return (l, t), np.array(s.grab({"left": l, "top": t, "width": r - l, "height": b - t}))[:, :, 2::-1].copy()


def _in_front(window) -> bool:
    """Brings the window to the front, and says whether it really is there. Windows
    often refuses at first; minimising and restoring helps then (defect D37)."""
    import ctypes
    from ctypes import wintypes
    u, handle = ctypes.WinDLL("user32"), wintypes.HWND(ui._handle(window))
    u.GetForegroundWindow.restype = wintypes.HWND
    for attempt in range(3):
        if u.GetForegroundWindow() == handle.value:
            return True
        halt.check()
        try:
            if attempt:
                u.ShowWindow(handle, 6)  # minimise
                time.sleep(.2)
                u.ShowWindow(handle, 9)  # restore
                u.SetForegroundWindow(handle)
            else:
                window.set_focus()
        except Exception:
            pass
        time.sleep(.6)
    return u.GetForegroundWindow() == handle.value


def _owner_of_point(x: int, y: int):
    import ctypes
    from ctypes import wintypes
    u = ctypes.WinDLL("user32")
    u.WindowFromPoint.argtypes, u.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
    u.GetAncestor.argtypes, u.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
    return u.GetAncestor(u.WindowFromPoint(wintypes.POINT(x, y)), 2)


def _click(x: int, y: int) -> None:
    import pyautogui
    halt.check()
    pyautogui.click(x, y)


def _moved(a, b):
    """Which pixels differ, pale colours too (a marked row is light blue)."""
    import cv2
    return cv2.absdiff(a, b).max(axis=2) > 12


def _changed(a, b, ignore) -> bool:
    """Is anything different, apart from the places to ignore and one blinking text
    cursor? "Bed 4" to "Bed 5" is 30 pixels, one digit of a record number 7 (review
    of 9de7fa2e), so there is no "small enough to forget"."""
    import cv2
    import numpy as np
    count, _, about, _ = cv2.connectedComponentsWithStats((_moved(a, b) & ~ignore).astype(np.uint8), connectivity=8)
    cursors = 0
    for _, _, w, h, area in about[1:count]:
        if w <= 3 and 8 <= h <= 48 and not cursors:
            cursors += 1
        elif area >= 3:
            return True
    return False


def _words(per_reader: List[List[Piece]], ignore) -> list:
    """What each reader read, outside the places to ignore."""
    out = []
    for pieces in per_reader:
        seen = []
        for t, l, top, r, b in pieces:
            y, x = int((top + b) / 2), int((l + r) / 2)
            if not (0 <= y < ignore.shape[0] and 0 <= x < ignore.shape[1] and ignore[max(int(top), 0):int(b) + 1, max(int(l), 0):int(r) + 1].any()):
                seen.append(re.sub(r"\W+", "", t.lower()))
        out.append(sorted(seen))
    return out


def _spread(mask, by: int = 12):
    import cv2
    import numpy as np
    return cv2.dilate(mask.astype(np.uint8), np.ones((2 * by + 1, 2 * by + 1), np.uint8)).astype(bool)


@dataclass
class Spot:
    app: str
    name: str
    window: Any
    handle: Any
    title: str
    size: tuple
    place: tuple
    seen: Any
    read: list


def aim(app: str, name: str, desktop=None) -> Tuple[Optional[Spot], str]:
    """(Spot, problem). Brings the window to the front; presses nothing."""
    window, problem = ui.find_window(app, ui._desktop(desktop))
    if window is None:
        return None, problem
    title = ui._name(window)
    if ui.process_name(window) in ui._BROWSERS or not re.search(r"\w", name):
        return None, f"I can't find '{name}' there."
    if ui._for_a_person(name) or ui._HUMAN_WINDOW.search(ui._plain(title)):
        return None, ui._REFUSED
    if not _in_front(window):
        return None, f"I couldn't bring {app} to the front, so I can't look for '{name}'."
    got = _grab(window)
    if got is None:
        return None, f"I can't see {app} on the screen."
    text = read_all(got[1])
    if not text:
        return None, f"{app} doesn't tell me what its buttons are called, and I can't read pictures of the screen on this PC."
    if any(_asks_a_secret(pieces) for pieces in text):
        return None, ui._REFUSED
    found = look_for(name, text)
    if len(found) != 1:
        return None, f"I can't find '{name}' there." if not found else f"I see '{name}' in {len(found)} places, so I can't tell which one."
    return Spot(app, name, window, ui._handle(window), title, got[1].shape, found[0], got[1], text), ""


def press(spot: Spot, desktop=None, wait: float = 4.0) -> Outcome:
    app, name, window = spot.app, spot.name, spot.window

    def no(text: str, code: str) -> Outcome:
        return Outcome(False, False, text, code)
    changed = ui._CHANGED.format(app)
    desktop = ui._desktop(desktop)
    try:
        now = {ui._handle(w): ui._name(w) for w in desktop.windows()}
    except Exception:
        return no("I can't read the screen on this PC.", "unreadable")
    if spot.handle is None or now.get(spot.handle) != spot.title:
        return no(changed, "target_changed")
    if not _in_front(window):
        return no(f"I couldn't bring {app} to the front, so I didn't do it.", "not_in_front")
    first = _grab(window)
    time.sleep(1.2 if wait else 0)
    before = _grab(window)
    if first is None or before is None or first[1].shape != spot.size or before[1].shape != spot.size:
        return no(changed, "target_changed")
    restless = _spread(_moved(first[1], before[1]))  # a clock, a graph: changes there prove nothing
    l, t, r, b = (int(v) for v in spot.place)
    if restless.mean() > .3 or restless[max(t, 0):b, max(l, 0):r].any():
        return no(f"{app}'s screen keeps moving, so I can't be sure where '{name}' is. I didn't do it.", "restless")
    if _changed(spot.seen, before[1], restless):
        return no(changed, "target_changed")
    text = read_all(before[1])
    if not text or _words(text, restless) != _words(spot.read, restless):
        return no(changed, "target_changed")  # another bed or record number, however alike it looks
    found = look_for(name, text)
    x, y = _middle(spot.place)
    if len(found) != 1 or abs(_middle(found[0])[0] - x) > 6 or abs(_middle(found[0])[1] - y) > 6:
        return no(changed, "target_changed")
    at = int(before[0][0] + x), int(before[0][1] + y)
    latest, handles = _grab(window), ui._handles(desktop)  # reading took a second or two
    if latest is None or latest[0] != before[0] or latest[1].shape != spot.size or _changed(before[1], latest[1], restless):
        return no(changed, "target_changed")
    if _owner_of_point(*at) != spot.handle:
        return no(f"Something is lying on top of '{name}' in {app}, so I didn't do it.", "covered")
    try:
        _click(*at)
    except Exception as e:
        return Outcome(False, None, f"Windows gave an error when I clicked '{name}' in {app}, so I can't tell if it worked. "
                                    "Please look before trying again.", f"press_failed:{type(e).__name__.lower()}")
    near = restless.copy()  # the button's own look changes when the mouse is over it
    high = b - t
    near[max(t - 2 * high, 0):b + 2 * high, max(l - 4 * high, 0):r + 4 * high] = True
    end = time.time() + wait
    while True:
        if handles and ui._handles(desktop) != handles:
            return Outcome(True, True, f"I clicked '{name}' in {app}, and a window opened or closed.", "pressed")
        after = _grab(window)
        if after is not None and (after[1].shape != spot.size or _changed(before[1], after[1], near)):
            return Outcome(True, True, f"I clicked '{name}' in {app}, and the app changed.", "pressed")
        if time.time() >= end:
            return Outcome(True, None, f"I clicked '{name}' in {app}, but I couldn't see anything change.", "no_change")
        time.sleep(.3)
