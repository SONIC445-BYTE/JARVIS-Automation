"""Hypo and hyper: one small sound between them, and the opposite illness.

Measured with computer voices (speech-eval run 51373247746, 56 sentences with such a
word): "hypotension" was written as "hypertension" in 3 of 14, and hyper as hypo in 3 of 28,
as good words that nobody would stumble over. Two ears don't help: in 4 of these 6 the
second ear made the same mistake. So in words that will be written down JARVIS says the
word with its meaning and asks. "No", "not", "negative", "left" and "right" were garbled
in 3 of 224 and never turned into the opposite, so those aren't asked about.
"""
from __future__ import annotations

import re
from typing import List, NamedTuple

#: What stands behind hypo/hyper -> what is low or high, for the ear.
_WHAT = {"tension": "blood pressure", "tensive": "blood pressure", "glycemia": "sugar", "glycaemia": "sugar", "glycemic": "sugar", "glycaemic": "sugar",
         "thyroid": "thyroid", "thyroidism": "thyroid", "parathyroidism": "parathyroid", "parathyroid": "parathyroid", "pnea": "breathing", "pnoea": "breathing", "perfusion": "blood flow",
         "oxic": "oxygen", "albuminemia": "albumin", "albuminaemia": "albumin", "proteinemia": "protein", "proteinaemia": "protein", "insulinemia": "insulin", "insulinaemia": "insulin",
         "gonadism": "hormones", "cortisolism": "cortisol", "aldosteronism": "aldosterone", "coagulable": "clotting", "vitaminosis": "vitamin", "reflexic": "reflexes", "kalemia": "potassium", "kalaemia": "potassium", "natremia": "sodium", "natraemia": "sodium",
         "calcemia": "calcium", "calcaemia": "calcium", "magnesemia": "magnesium", "magnesaemia": "magnesium", "phosphatemia": "phosphate", "phosphataemia": "phosphate",
         "chloremia": "chloride", "chloraemia": "chloride", "uricemia": "uric acid", "uricaemia": "uric acid", "lipidemia": "fat in the blood", "lipidaemia": "fat in the blood",
         "thermia": "temperature", "volemia": "fluid", "volaemia": "fluid", "volemic": "fluid", "volaemic": "fluid", "tonia": "muscle tone", "tonic": "tone or salt", "tonicity": "tone",
         "reflexia": "reflexes", "ventilation": "breathing", "capnia": "carbon dioxide", "oxia": "oxygen", "oxemia": "oxygen", "oxaemia": "oxygen", "osmolar": "salt", "osmolality": "salt"}
#: Here "low" and "high" would be the wrong words.
_SAID = {"plasia": ("too little grown", "too much grown"), "plastic": ("too little grown", "too much grown"), "trophy": ("wasted", "enlarged"), "trophic": ("wasted", "enlarged"),
         "echoic": ("darker on the scan", "brighter on the scan"), "dense": ("darker on the scan", "brighter on the scan"), "density": ("darker on the scan", "brighter on the scan"),
         "intense": ("darker on the scan", "brighter on the scan"), "intensity": ("darker on the scan", "brighter on the scan"), "pigmentation": ("paler skin", "darker skin"),
         "pigmented": ("paler", "darker"), "chromic": ("paler", "darker"), "metropia": ("short sight", "long sight"), "mobility": ("moves too little", "moves too much"),
         "active": ("too little active", "too active"), "activity": ("too little active", "too active"), "kinesia": ("moves too little", "moves too much"), "kinetic": ("moves too little", "moves too much"),
         "esthesia": ("feels too little", "feels too much"), "aesthesia": ("feels too little", "feels too much"), "algesia": ("feels less pain", "feels more pain")}
for _stem in [s for s in _WHAT if s.endswith(("emia", "aemia"))]:
    _WHAT[_stem[:-1] + "c"] = _WHAT[_stem]  # hypokalemia, hypokalemic
_WORD = re.compile(r"\b(hypo|hyper)[\s-]?(" + "|".join(sorted([*_WHAT, *_SAID], key=len, reverse=True)) + r")(s?)\b", re.I)


class Found(NamedTuple):
    word: str     # as one word: "hypertension"
    meaning: str  # "high blood pressure"
    start: int
    end: int

    @property
    def other(self) -> "Found":
        low = self.word.startswith("hypo")
        return _found(("hyper" if low else "hypo") + self.word[4 if low else 5:], self.start, self.end)


def _found(word: str, start: int, end: int) -> Found:
    low, stem = word.startswith("hypo"), re.sub(r"^(?:hypo|hyper)", "", word)
    stem = stem if stem in _WHAT or stem in _SAID else stem[:-1]
    meaning = _SAID[stem][0 if low else 1] if stem in _SAID else f"{'low' if low else 'high'} {_WHAT[stem]}"
    return Found(word, meaning, start, end)


def find(text: str) -> List[Found]:
    return [_found((m[1] + m[2] + m[3]).lower(), m.start(), m.end()) for m in _WORD.finditer(text or "")]


def with_word(text: str, found: Found, word: str) -> str:
    return text[:found.start] + word + text[found.end:]


def question(found: List[Found], n: int, other: bool = False) -> str:
    """Each place by itself: "hypertension in the mother and hypertension in the baby"."""
    f = found[n].other if other else found[n]
    stem = lambda x: re.sub(r"^(?:hypo|hyper)", "", x.word).rstrip("s")  # noqa: E731
    nth = sum(stem(x) == stem(found[n]) for x in found[:n])
    start = "Then is it" if other else "Let me check one word:" if not nth else f"And the {('second', 'third', 'fourth', 'fifth')[min(nth, 4) - 1]} one:"
    return f"{start} {f.word}, {f.meaning}? Say yes or no."
