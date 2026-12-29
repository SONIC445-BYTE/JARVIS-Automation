"""
Checking that an action really happened, before JARVIS says it did
(Phase 6, v3.25; live-run defects D34-D37).

The 2026-12-22 recorded run showed three "OK"s for things that didn't
happen. The rule from here on: a connector reports one of three states,
and JARVIS says which one --

  VERIFIED     seen on screen (window title / window text)
  UNVERIFIED   done, but the screen couldn't be read to confirm it
               (e.g. no accessibility access); said out loud as such
  FAILED       the check ran and the result isn't there

These helpers return None when the screen can't be read at all (not
Windows, pywinauto missing), so callers can tell UNVERIFIED from FAILED.
"""
from __future__ import annotations

import re
import time
from typing import List, Optional

from AgentCore import halt


def _uia_desktop():
    try:
        from pywinauto import Desktop  # Windows only
        return Desktop(backend="uia")
    except Exception:
        return None


def window_titles() -> Optional[List[str]]:
    try:
        import pygetwindow
        return [t for t in pygetwindow.getAllTitles() if t]
    except Exception:
        d = _uia_desktop()
        if d is None:
            return None
        try:
            return [w.window_text() for w in d.windows() if w.window_text()]
        except Exception:
            return None


_BROWSER_SUFFIX = re.compile(r"\s+[-\u2013\u2014]\s+(Google Chrome|Microsoft\u200b? Edge|Microsoft Edge|Mozilla Firefox|Brave|Opera)$",
                             re.IGNORECASE)
_BROWSER_ONLY = re.compile(r"^(Google Chrome|Microsoft Edge|Mozilla Firefox|Brave|Opera|New Tab)$", re.IGNORECASE)
CHROME_SETUP = re.compile(r"Sign in to Chrome|Welcome to Chrome|Make Chrome your own|Turn on sync", re.IGNORECASE)


def page_part(title: str) -> str:
    """The page's own title, without the browser's name: "X - Google
    Chrome" -> "X"; a bare "Google Chrome" window -> "". (2nd live run:
    the pattern "Google" matched the browser's own name and JARVIS said
    "Google is open: Google Chrome" for a blank Chrome window.)"""
    t = (title or "").strip()
    if _BROWSER_ONLY.match(t):
        return ""
    return _BROWSER_SUFFIX.sub("", t)


def wait_for_title(pattern: str, timeout: float = 10.0, poll: float = 0.5) -> Optional[str]:
    """First window whose PAGE title (browser name removed) matches
    `pattern` (regex, case-insensitive) within timeout; returns that page
    title. Returns "" if titles are readable but none matched, None if
    titles can't be read at all."""
    rx = re.compile(pattern, re.IGNORECASE)
    end = time.time() + timeout
    seen_any = False
    while True:
        titles = window_titles()
        if titles is not None:
            seen_any = True
            for t in titles:
                p = page_part(t)
                if p and rx.search(p):
                    return p
        if time.time() >= end:
            return "" if seen_any else None
        halt.sleep(poll)


def window_text(title_pattern: str, timeout: float = 3.0) -> Optional[str]:
    """All text inside the first window whose title matches, joined; None
    if the screen can't be read (so the caller says UNVERIFIED, not FAILED)."""
    d = _uia_desktop()
    if d is None:
        return None
    rx = re.compile(title_pattern, re.IGNORECASE)
    end = time.time() + timeout
    while True:
        try:
            for w in d.windows():
                if rx.search(w.window_text() or ""):
                    parts = [w.window_text() or ""]
                    for el in w.descendants():
                        try:
                            parts.append(el.window_text() or "")
                            iface = getattr(el, "iface_value", None)
                            if iface is not None:
                                parts.append(iface.CurrentValue or "")
                        except Exception:
                            continue
                    return "\n".join(p for p in parts if p)
        except Exception:
            return None
        if time.time() >= end:
            return ""
        halt.sleep(0.3)


def normalize_space(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()


# ---------------- review F1-F6 (2026-12-22) ----------------

def active_title() -> Optional[str]:
    """Title of the window that really has focus, or None if unreadable."""
    try:
        import pygetwindow
        w = pygetwindow.getActiveWindow()
        return (w.title or "") if w is not None else ""
    except Exception:
        return None


def is_browser_title(title: str) -> bool:
    """True only for a real browser window title ("<page> - Google Chrome")."""
    return bool(_BROWSER_SUFFIX.search((title or "").strip())) or bool(_BROWSER_ONLY.match((title or "").strip()))


# Lower case only: browsers show addresses that way, while "Booking.com" and
# "Node.js" are real page titles.
_BARE_ADDRESS = re.compile(r"^(?:https?://)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:[/?#]\S*)?$")


#: What Chrome shows before a page has given its title (live run 51058376898:
#: "go to example.com" was called done on "Untitled").
_NO_TITLE_YET = re.compile(r"^(?:untitled|about:blank|loading(?:\.{3}|\u2026)?)$", re.IGNORECASE)


def front_process() -> str:
    """Program name of the window in front ("chrome"), "" if unknown."""
    try:
        import ctypes
        import psutil
        user32 = ctypes.windll.user32
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), ctypes.byref(pid))
        return re.sub(r"\.exe$", "", psutil.Process(pid.value).name().lower())
    except Exception:
        return ""


def idle_seconds() -> Optional[float]:
    """How long nobody has touched the keyboard or mouse; None: Windows won't say."""
    try:
        import ctypes

        class Last(ctypes.Structure):
            _fields_ = [("size", ctypes.c_uint), ("time", ctypes.c_uint)]
        last = Last(ctypes.sizeof(Last), 0)
        if not ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last)):
            return None
        return ((ctypes.windll.kernel32.GetTickCount() - last.time) & 0xFFFFFFFF) / 1000
    except (AttributeError, OSError):
        return None


def wait_for_front(program: str, timeout: float = 12.0, poll: float = 0.5) -> bool:
    """Is a window of this program in front ("whatsapp" also matches
    "whatsapp.root")? False if it never was, or Windows won't say."""
    end = time.time() + timeout
    while True:
        front = front_process()
        if front == program or front.startswith(program + "."):
            return True
        if time.time() >= end:
            return False
        halt.sleep(poll)


def wait_for_active_page(pattern: str, timeout: float = 20.0, poll: float = 0.5,
                         exclude: Optional[str] = None, browser_only: bool = False) -> Optional[str]:
    """F1: the page title of the FOREGROUND window (browser name removed)
    must match -- not any window anywhere, and never the browser's own
    name. Returns the page title, "" if it never matched, None if the
    foreground window can't be read."""
    rx = re.compile(pattern, re.IGNORECASE)
    end = time.time() + timeout
    readable = False
    while True:
        t = active_title()
        if t is not None:
            readable = True
            p = page_part(t)
            if browser_only and not is_browser_title(t):
                p = ""                                 # re-review: Notepad in front is not a web page
            if _BARE_ADDRESS.match(p) or _NO_TITLE_YET.match(p):
                p = ""   # still loading, or an error page: the site never gave a title
            if p and rx.search(p) and p != exclude:   # review M2: must be a NEW page
                return p
        if time.time() >= end:
            return "" if readable else None
        halt.sleep(poll)


def _num(s: str) -> Optional[float]:
    s = (s or "").replace(",", "").replace("\u202f", "").replace(" ", "").rstrip(".")
    s = re.sub(r"^Displayis", "", s, flags=re.IGNORECASE)
    try:
        return float(s)
    except ValueError:
        return None


def calculator_display() -> Optional[float]:
    """F2: the number on Calculator's result display ONLY -- not the
    expression line, not history, not memory. Windows 10/11 Calculator:
    the element with AutomationId "CalculatorResults" ("Display is 96").
    Classic calc: the single numeric Static control. None if it can't be
    read or is ambiguous."""
    d = _uia_desktop()
    if d is None:
        return None
    try:
        for w in d.windows():
            if not re.search(r"^Calculator$", w.window_text() or "", re.IGNORECASE):
                continue
            nums = []
            for el in w.descendants():
                try:
                    if (el.element_info.automation_id or "") == "CalculatorResults":
                        return _num(el.window_text())
                    if (el.element_info.class_name or "") == "Static":
                        v = _num(el.window_text())
                        if v is not None:
                            nums.append(v)
                except Exception:
                    continue
            return nums[0] if len(nums) == 1 else None
    except Exception:
        return None
    return None


def same_number(shown: Optional[float], expected: float) -> bool:
    if shown is None:
        return False
    return abs(shown - expected) <= max(1e-9, abs(expected) * 1e-9)


def document_text(title_pattern: str) -> Optional[str]:
    """F6: the text of the editor's DOCUMENT only (classic Notepad's Edit
    box via ValuePattern; Windows 11 Notepad's RichEdit via TextPattern),
    never the title bar or menus. None if no document can be read."""
    d = _uia_desktop()
    if d is None:
        return None
    rx = re.compile(title_pattern, re.IGNORECASE)
    try:
        for w in d.windows():
            if not rx.search(w.window_text() or ""):
                continue
            best = None
            for el in w.descendants():
                try:
                    ctype = el.element_info.control_type
                    if ctype not in ("Document", "Edit"):
                        continue
                    text = None
                    try:
                        text = el.iface_text.DocumentRange.GetText(-1)
                    except Exception:
                        try:
                            text = el.iface_value.CurrentValue
                        except Exception:
                            text = None
                    if text is not None and (best is None or len(text) > len(best)):
                        best = text
                except Exception:
                    continue
            return best
    except Exception:
        return None
    return None
