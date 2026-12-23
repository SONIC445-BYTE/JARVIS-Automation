"""A number is believed only if two ears heard it.

In the hearing test (speech-eval run 51310122542) Whisper wrote "potassium 3.21" for 3.1,
"sodium 1.32" for 132 and "1.255 mg" for 1.25 in 3 of 225 sentences, and sounded sure.
The quick ear hears numbers as words ("three point one"), with another model and another
way of writing, so the two rarely make the same mistake. Where they differ, JARVIS asks.
"""
from __future__ import annotations

import re
from itertools import product
from typing import List, Optional, Sequence, Tuple

_ONES = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 20 + 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
#: What a number sounds like when an ear writes an ordinary word for it.
_LIKE = {"to": "two", "too": "two", "for": "four", "fore": "four", "won": "one", "ate": "eight"}
_MANY = {"hundred": 100, "thousand": 1000, "lakh": 100000}
Run = Tuple[int, int, str]  # first and last word (as in a slice), and the digits


def runs(words: Sequence[str]) -> List[Run]:
    """Each stretch of number words as its digits: "one twenty over eighty" is 120 and 80,
    "three point one" is 3.1, "six thirty" and "6:30" are both 630. How people group the
    digits doesn't matter; which digits, and where the point is, does."""
    out: List[Run] = []
    text, start, small, big = "", 0, None, 0  # digits so far; its first word; a number being built ("one hundred twenty")

    def put() -> None:
        nonlocal text, small, big
        if small is not None or big:
            text += str(big + (small or 0))
        small, big = None, 0

    def close(end: int) -> None:
        nonlocal text
        put()
        if text.strip("."):
            out.append((start, end, text.strip(".")))
        text = ""
    for i, w in enumerate(words):
        if i and words[i - 1] == "point" and (text or small is not None):
            w = _LIKE.get(w, w)  # "four point to"
        glued = re.fullmatch(r"(\d+)/(\d+)|[a-z]+(\d+)", w)  # 120/80, b12
        if glued:
            close(i)
            out += [(i, i + 1, d) for d in glued.groups() if d]
            continue
        inside = bool(text) or small is not None or big > 0
        if w in _ONES or w in _TENS or re.fullmatch(r"\d[\d:]*(?:\.\d+)?", w) or w == "oh" and inside:
            if not inside:
                start = i
            if big and small is None and not text and (w in _ONES or w in _TENS or w.isdigit() and int(w) < 100000):
                small = _ONES.get(w, _TENS.get(w)) if not w.isdigit() else int(w)  # "eleven thousand five", "1 lakh 20000"
            elif w in _TENS:
                if small is not None and not (small % 100 == 0 and small):
                    put()  # "one twenty" is 1 and 20 side by side: 120
                small = (small or 0) + _TENS[w]
            elif w in _ONES and small is not None and (small % 100 == 0 and small or small % 10 == 0 and small % 100 >= 20 and _ONES[w] < 10):
                small += _ONES[w]
            else:
                put()
                if w in _ONES or w == "oh":
                    small = _ONES.get(w, 0)
                else:
                    text += w.replace(":", "")
        elif w in _MANY and inside:
            if small is None and re.fullmatch(r"\d+", text):
                text, small = "", int(text)  # "5 thousand"
            if w == "hundred":
                small = (small or 1) * 100
            else:
                big, small = big + (small or 1) * _MANY[w], None
        elif w == "point" and i + 1 < len(words) and (inside and words[i + 1] in _LIKE or words[i + 1] in _ONES or words[i + 1] in _TENS or words[i + 1] == "oh" or words[i + 1][:1].isdigit()):
            if not inside:
                start = i
                text = "0"
            put()
            text += "."
        elif w == "and" and small and small % 100 == 0 and i + 1 < len(words) and (words[i + 1] in _ONES or words[i + 1] in _TENS):
            continue  # "one hundred and twenty"
        else:
            close(i)
    close(len(words))
    return out


def differences(first: Sequence[str], second: Sequence[str]) -> List[Tuple[int, int, List[str]]]:
    """Where the first ear's number isn't the second's: (its place, the number as the first
    ear wrote it, then as the second heard it, if that can be told)."""
    found: List[Tuple[int, int, List[str]]] = []
    for a, b, other in _apart(first, second):
        said = " ".join(first[a:b])
        if said in _LIKE:
            found.append((a, b, [other]))
            continue
        if "/" in said:  # 120/80 is one word and two numbers
            other = ""
        found.append((a, b, [said] + ([other] if other else [])))
    return [f for i, f in enumerate(found) if f[:2] not in [g[:2] for g in found[:i]]]


def _digits(found: List[Run]) -> List[str]:
    return [re.sub(r"^0+(?=\d)", "", d) for _, _, d in found]


def _as_number(words: Sequence[str], wanted: List[str]) -> Optional[List[int]]:
    """Which of its "to" and "for" must be numbers so that it says `wanted`; None if
    that doesn't help."""
    may = [i for i, w in enumerate(words) if w in _LIKE][:4]
    for choice in sorted(product((False, True), repeat=len(may)), key=sum):
        picked = [i for i, yes in zip(may, choice) if yes]
        if _digits(runs([_LIKE[w] if i in picked else w for i, w in enumerate(words)])) == wanted:
            return picked
    return None


def _apart(first: Sequence[str], second: Sequence[str]) -> List[Tuple[int, int, str]]:
    a, b = runs(first), runs(second)
    plain = lambda t: re.sub(r"^0+(?=\d)", "", t)  # noqa: E731
    if _as_number(second, _digits(a)) is not None:  # "give to tablets" is no other number than 2
        return []
    lost = _as_number(first, _digits(b))
    if lost:  # the first ear wrote "give to tablets", the second heard a number there
        between = lambda i: any(e == i for _, e, _ in a) and any(s == i + 1 for s, _, _ in a)  # noqa: E731  ("5 to 7 days")
        return [(i, i + 1, str(_ONES[_LIKE[first[i]]])) for i in lost if not between(i)]
    if len(a) == len(b):
        return [(x, y, "" if plain(d) == plain(e) else e) for (x, y, d), (_, _, e) in zip(a, b) if plain(d) != plain(e)]
    left = [plain(x[2]) for x in b]
    out = []
    for x, y, d in a:
        if plain(d) in left:
            left.remove(plain(d))
        else:
            out.append((x, y, ""))
    return out
