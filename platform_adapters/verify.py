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


def wait_for_title(pattern: str, timeout: float = 10.0, poll: float = 0.5) -> Optional[str]:
    """First window title matching `pattern` (regex, case-insensitive)
    within timeout. Returns "" if titles are readable but none matched,
    None if titles can't be read at all."""
    rx = re.compile(pattern, re.IGNORECASE)
    end = time.time() + timeout
    seen_any = False
    while True:
        titles = window_titles()
        if titles is not None:
            seen_any = True
            for t in titles:
                if rx.search(t):
                    return t
        if time.time() >= end:
            return "" if seen_any else None
        time.sleep(poll)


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
        time.sleep(0.3)


def normalize_space(s: str) -> str:
    return re.sub(r"\s+", " ", s or "").strip().lower()
