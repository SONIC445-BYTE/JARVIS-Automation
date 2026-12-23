"""
Turn what the offline speech recogniser writes into something the skills can
parse. Vosk writes numbers as words and splits a.m./p.m.:
  "set volume to forty five"            -> "set volume to 45"
  "remind me to call ward at seven thirty p m" -> "... at 7:30 pm"
  "wake me up at six a m"               -> "... at 6 am"
  "remind me in ten minutes to ..."     -> "... in 10 minutes ..."
Only number words, "p m"/"a m" and "o'clock" are changed; everything else is
left as it was.
"""
from __future__ import annotations

import re

_UNITS = {"zero": 0, "oh": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12,
          "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16, "seventeen": 17,
          "eighteen": 18, "nineteen": 19}
_TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60,
         "seventy": 70, "eighty": 80, "ninety": 90}


def _words_to_numbers(text: str) -> str:
    out, i = [], 0
    toks = text.split()
    while i < len(toks):
        w = toks[i].lower()
        if w in ("one", "a") and i + 1 < len(toks) and toks[i + 1].lower() == "hundred":
            out.append("100")
            i += 2
            continue
        if w == "hundred":
            out.append("100")
            i += 1
            continue
        if w in _TENS:
            n = _TENS[w]
            if i + 1 < len(toks) and toks[i + 1].lower() in _UNITS and 0 < _UNITS[toks[i + 1].lower()] < 10:
                n += _UNITS[toks[i + 1].lower()]
                i += 1
            out.append(str(n))
        elif w in _UNITS and w != "oh":
            out.append(str(_UNITS[w]))
        elif w == "oh" and out and out[-1].isdigit() and i + 1 < len(toks) and toks[i + 1].lower() in _UNITS:
            # "seven oh five" -> 7 05
            out.append("0" + str(_UNITS[toks[i + 1].lower()]))
            i += 1
        else:
            out.append(toks[i])
        i += 1
    return " ".join(out)


def normalize(text: str) -> str:
    t = " ".join(text.strip().split())
    t = re.sub(r"\b([ap])\s*\.?\s*m\b\.?", lambda m: m.group(1).lower() + "m", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d{1,2})\.([0-5]\d) ?([ap]m)\b", r"\1:\2 \3", t)  # "3.30 pm", as it is written in India
    t = re.sub(r"\bo'?\s*clock\b", "", t, flags=re.IGNORECASE)
    t = _words_to_numbers(t)
    # "7 30 pm" / "7 05" after "at|for" -> "7:30 pm"
    t = re.sub(r"\b(at|for)\s+(\d{1,2})\s+(\d{2})\b", r"\1 \2:\3", t, flags=re.IGNORECASE)
    t = re.sub(r"\b(\d+)\s+percent\b", r"\1 percent", t, flags=re.IGNORECASE)
    return " ".join(t.split())
