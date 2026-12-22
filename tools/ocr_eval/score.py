"""Scorer for the document-reading test. No engine code here, so any engine is
scored the same way."""
from __future__ import annotations

import re
import unicodedata


def normalise(text: str) -> str:
    """NFC, joiners removed, whitespace collapsed. Case is kept, and digits are
    kept in their own script: reading '3' for '৩' is an error."""
    text = unicodedata.normalize("NFC", text or "")
    text = re.sub("[\u200b\u200c\u200d\ufeff]", "", text)
    return " ".join(text.split())


def edit_distance(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def char_errors(truth: str, read: str) -> tuple[int, int]:
    """(errors, characters in the truth)."""
    t, r = normalise(truth), normalise(read)
    return edit_distance(t, r), len(t)


def critical_found(critical, read: str) -> tuple[int, int]:
    """How many drug names and numbers came through exactly. A number must stand
    alone: '500' inside '5000' or '1500' does not count, and each reading is
    used once, so two expected '500's need two."""
    left = normalise(read)
    ok = 0
    for want in sorted((normalise(c) for c in critical), key=len, reverse=True):
        m = re.search(rf"(?<![\d.]){re.escape(want)}(?![\d]|\.\d)", left) if want[0].isdigit() \
            else re.search(re.escape(want), left)
        if m:
            ok += 1
            left = left[:m.start()] + " " + left[m.end():]
    return ok, len(critical)
