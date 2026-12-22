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


_DIGITS = {ord(c): str(i % 10) for block in ("\u0966\u0967\u0968\u0969\u096a\u096b\u096c\u096d\u096e\u096f",
                                             "\u09e6\u09e7\u09e8\u09e9\u09ea\u09eb\u09ec\u09ed\u09ee\u09ef")
           for i, c in enumerate(block)}


def same_digits(text: str) -> str:
    """Hindi and Bengali digits as 0-9, to ask a second question: is the VALUE
    right, whichever digits the engine wrote it in? "\u096b\u0966\u0966 mg" for "500 mg" is
    a right value; "7 litre" for "1 litre" never is."""
    return (text or "").translate(_DIGITS)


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


def _present(want: str, line: str) -> int:
    """How often the value stands alone in the line. A neighbouring letter,
    digit, comma, slash, minus sign or decimal makes it a different value."""
    n = 0
    for m in re.finditer(re.escape(want), line):
        before, after = line[:m.start()], line[m.end():]
        if re.search(r"[\w\u0900-\u09ff,/\-<>]$|\d\.$|(?:^|\s)\.$", before) or re.match(r"[\w\u0900-\u09ff/\-]|[.,]\d", after):
            continue
        if " " in want and re.search(r"(?:^|\s)\d+ $", before):
            continue  # "1 500 mg" for "500 mg"; plain digit groups (a phone number) are fine
        n += 1
    return n


def critical_found(critical, truth_lines, read: str) -> tuple[int, int]:
    """Each drug name or number, WITH its unit, must be in the line that was
    read for its own line. So a wrong unit, a value on the wrong drug's line,
    or one of two repeats misread is an error. Upper/lower case is ignored."""
    got = [normalise(l).casefold() for l in (read or "").splitlines() if l.strip()]
    ok = 0
    for n, truth in enumerate(truth_lines):
        wants = [normalise(v).casefold() for i, v in critical if i == n]
        if not wants:
            continue
        t = normalise(truth).casefold()
        line = min(got, key=lambda g: edit_distance(t, g), default="")
        if edit_distance(t, line) > 0.6 * len(t):
            line = ""  # this line was not read at all
        for want in set(wants):
            ok += min(wants.count(want), _present(want, line))
    return ok, len(critical)
