"""Hearing a short answer after JARVIS asked something: yes, no, or which one.

A wrong "yes" starts an action. Measured on 27 answers and 30 other things people say
(5 Indian-English and 2 American computer voices, speech-eval run 51285541908):

  the ear may choose from              yes heard   no heard   others taken for a yes
  answers only                           56/56       69/70         35/343 ("chest", "dress")
  answers and everyday words             55/56       67/70          1/343 ("guess")

So the second is used, and a yes counts only if the same model, free to write any
word, also wrote a yes. A yes that only the main ear heard never counts.

What JARVIS takes for a yes is decided here (`is_yes`) and nowhere else, so that the
ears and the brain can't disagree about it.
"""
from __future__ import annotations

import json
import re
from typing import Callable, Optional

_SIMPLE = ("yes", "yeah", "yep", "sure", "ok", "okay", "confirm")
_DO_IT = ("go ahead", "do it", "install it", "apply it", "press it", "type it", "continue", "confirm")
WHOLE_YES = frozenset(_SIMPLE + _DO_IT + tuple(f"{a} {b}" for a in _SIMPLE for b in _DO_IT) + ("yes yes",))
#: And after "Did you say ceftriaxone?".
RIGHT_NAME = frozenset(("yes", "yeah", "yes yes", "yep", "correct", "right", "yes right", "yes correct"))

YES = ("yes", "yeah", "yep", "sure", "ok", "okay", "confirm", "correct", "right", "continue", "go ahead", "do it", "yes please", "yes do it", "yes go ahead", "ok do it", "okay do it",
       "okay go ahead", "yes yes", "yes confirm", "yes correct", "yes right", "install it", "apply it", "press it", "type it")
NO = ("no", "nope", "none", "cancel", "stop", "wait", "never mind", "no thanks", "not now", "do not", "don't", "none of these", "none of them", "neither", "no no")
WHICH = ("one", "two", "three", "first", "second", "third", "number one", "number two", "number three", "the first", "the second", "the third", "the first one", "the second one", "the third one")
#: Everyday words, so that other speech has somewhere to go than a yes.
OTHERS = """a about after again all am an and any are as at back bad be bed best bless but by call can chest come could day did does down dress for from get give good
guess has have he head hello her here him his how i if in is it just know last left less let look low make me mess more morning my nest next night nose note now nurse of off on open or our
out outside patient please press rest said say says second see she show slow snow so some stable stress success test that the their them then there they this time to today too up us vest was
we well west what when where which who will with won yard yesterday yet you your""".split()


def _words(text: Optional[str], but: tuple) -> str:
    said = "".join(c if c.isalnum() or c in "' " else " " for c in (text or "").lower().replace("\u2019", "'")).split()
    return " ".join(w for w in said if w not in but)


def is_yes(text: Optional[str]) -> bool:
    """Only a reply that is a yes and nothing else (review A1). "please don't",
    "yes, no wait" and "do it later" used to count as yes."""
    return _words(text, ("jarvis", "please", "thanks")) in WHOLE_YES


def is_right_name(text: Optional[str]) -> bool:
    return _words((text or "").replace("'", " "), ("the", "number", "please", "jarvis", "option", "it", "is", "s")) in RIGHT_NAME


def meaning(text: str) -> str:
    """"yes", "no", "which", or "" for anything else, half sentences included."""
    text = " ".join(text.split())
    return "yes" if text in YES or is_yes(text) or is_right_name(text) else "no" if text in NO else "which" if text in WHICH else ""


def settle(among: str, free: str) -> str:
    """The answer, or "". `among`: heard with a choice of answers and everyday words;
    `free`: what the same model wrote with every word to choose from."""
    kind = meaning(among)
    return "" if kind == "yes" and meaning(free) != "yes" else among if kind else ""


def listener(model) -> Callable[[bytes, str], str]:
    from vosk import KaldiRecognizer
    ear = KaldiRecognizer(model, 16000, json.dumps(sorted({*YES, *NO, *WHICH, *OTHERS}) + ["[unk]"]))

    def hear(sound: bytes, free: str) -> str:
        try:
            ear.Reset()
            ear.AcceptWaveform(sound)
            return settle(re.sub(r"\s+", " ", json.loads(ear.FinalResult()).get("text") or ""), free)
        except Exception as e:
            print(f"[Ear] answers not heard separately this time: {type(e).__name__}")
            return ""
    return hear


def no_yes_from(text: Optional[str]) -> str:
    """The main ear's words when the small ear heard no answer: a yes that only the
    main ear heard doesn't count."""
    return "" if meaning(_words(text, ())) == "yes" else text or ""
