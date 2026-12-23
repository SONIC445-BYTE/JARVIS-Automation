"""A number is believed only if two ears heard it.

In the hearing test (speech-eval run 51310122542) Whisper wrote "potassium 3.21" for 3.1,
"sodium 1.32" for 132 and "1.255 mg" for 1.25 in 3 of 225 sentences, and sounded sure.
The quick ear hears numbers as words ("three point one"), with another model and another
way of writing, so the two rarely make the same mistake. Where they differ, in a number or in
how many there are, JARVIS says the whole sentence and asks (jarvis._settle_numbers).
"""
from __future__ import annotations

import re
from itertools import product
from typing import List, Optional, Sequence, Tuple

_ONES = {w: n for n, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split())}
_TENS = {w: 20 + 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
#: What a number sounds like when an ear writes an ordinary word for it.
_LIKE = {"to": "two", "too": "two", "for": "four", "fore": "four", "won": "one", "ate": "eight"}
_NTH = {w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), 1)}
#: In front of these a "to" can only be 2: "twenty to mg" is 22.
_UNITS = {"mg", "mcg", "g", "kg", "ml", "iu", "milligram", "milligrams", "microgram", "micrograms", "gram", "grams", "kilogram", "kilograms", "millilitre", "millilitres", "milliliter", "milliliters", "percent"}
_COUNTED = {"tablet", "tablets", "capsule", "capsules", "times", "time", "days", "day", "weeks", "week", "puffs", "puff", "drops", "drop", "doses", "dose", "units", "unit", "vials", "vial", "hours", "hourly", "hour", "sachet", "sachets", "spoon", "spoons", "ampoule", "ampoules", "pill", "pills", "month", "months", "night", "nights", "at"}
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
        if w in ("12", "twelve") and words[i + 1:i + 2] and words[i + 1] in ("noon", "midday", "midnight"):
            close(i)  # "12 noon" is "noon"
            continue
        nth = re.fullmatch(r"(\d+)(?:st|nd|rd|th)", w)
        if nth or w in _NTH:  # "2nd day" and "third day"; "twenty first" is 21
            tens = small if not nth and small in _TENS.values() and not text and not big else None
            if tens is None:
                close(i)
                start = i
            small, text = None, ""
            out.append((start, i + 1, nth[1] if nth else str((tens or 0) + _NTH[w])))
            continue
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
            elif re.fullmatch(r"\d+\.\d*", text) and w != "hundred":  # "1.5 lakh", "one point five lakh"
                text, small = "", float(text + str(small if small is not None else "")) * _MANY[w]
                text, small = str(round(small)), None
                continue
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


def _digits(words: Sequence[str]) -> List[str]:
    return [re.sub(r"^0+(?=\d)", "", d) for _, _, d in runs(words)]


def _starts_number(word: str) -> bool:
    return word in _ONES or word in _TENS or word[:1].isdigit()


def _sure(words: Sequence[str]) -> List[str]:
    """With the "to" and "for" in front of a unit written as numbers: "twenty to mg"."""
    return [_LIKE[w] if w in _LIKE and after in _UNITS else w for w, after in zip(words, [*words[1:], ""])]


def _with_like(words: Sequence[str], wanted: List[str]) -> Optional[List[str]]:
    """The words with a "to" or "for" written as the number it sounds like, so that they
    say `wanted`: "give to tablets". Never in front of another number: "to five units" is
    not 25 (review of 30d8b797)."""
    may = [i for i, w in enumerate(words) if w in _LIKE and not _starts_number((*words, "", "")[i + 1])][:4]
    for choice in sorted(product((False, True), repeat=len(may)), key=sum):
        picked = [i for i, yes in zip(may, choice) if yes]
        tried = [_LIKE[w] if i in picked else w for i, w in enumerate(words)]
        if _digits(tried) == wanted:
            return tried
    return None


def agree(first: Sequence[str], second: Sequence[str]) -> bool:
    """Did both ears hear the same numbers, in the same order, and no other?"""
    return _with_like(_sure(second), _digits(_sure(first))) is not None


def other_way(first: Sequence[str], second: Sequence[str]) -> str:
    """The first ear's sentence with the number as the second ear heard it, if only one
    differs and its place is clear; else ""."""
    first, second = _sure(first), _sure(second)
    a, b = runs(first), runs(second)
    if len(a) == len(b):
        apart = [(x, y, e) for (x, y, d), (_, _, e) in zip(a, b) if _digits([d]) != _digits([e])]
        if len(apart) == 1 and "/" not in "".join(first[apart[0][0]:apart[0][1]]):
            x, y, e = apart[0]
            return " ".join([*first[:x], e, *first[y:]])
        return ""
    return " ".join(_with_like(first, [re.sub(r"^0+(?=\d)", "", d) for _, _, d in b]) or [])


def outside(second, names: Sequence[Tuple[float, float]]) -> List[str]:
    """The second ear's words, without a single "three" that is a piece of a name: it
    writes "gifts of three excellent" for ceftriaxone. Only between other words of the
    same name: in "paracetamol two tablets" the first ear may have stretched the name
    over a dose that it left out, and that has to be noticed (review of 71a3a6b5)."""
    words = [w.text for w in second]
    within = lambda i, span: 0 <= i < len(second) and span[0] < (second[i].start + second[i].end) / 2 < span[1]  # noqa: E731
    for a, b, _ in runs(words):
        if b - a == 1 and _ONES.get(words[a], 99) <= 10 and words[b:b + 1] and words[b] not in _UNITS | _COUNTED and any(all(within(i, n) for i in (a - 1, a, a + 1)) for n in names):
            words[a] = "-"
    return words
