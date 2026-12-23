""""Open Notepad." ... "Type the patient is stable." ... "Save it." ... "Close it."

Each sentence used to stand alone, so "save it" meant nothing. JARVIS now remembers
which app it last worked in, for three minutes, and an order that says "it" (or a
"type ..." without an app, after Notepad) is read as the same order with the name in
it. The order then goes the usual way, with its usual checks and questions; closing
asks first, because "it" may not be what the person means.

Nothing is guessed: no app in the last three minutes, or other words, and the
sentence stays as it was."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import Optional

LONG = 180.0  # seconds
_END = r"(?: (?:please|for me|now|thanks|thank you))*[.!]?"
_ABOUT_IT = re.compile(rf"^(?:(?:can|could) you |please )?(?P<do>close|quit|exit|save) (?:it|this|that){_END}$", re.I)
_IN_IT = re.compile(rf"^(?P<do>type|write|press|click|tap) (?P<what>\S.*?) (?:in|into|on) (?:it|there){_END}$", re.I)
_TYPE = re.compile(rf"^(?:type|write) (?P<what>(?!down\b|(?:1|2|3|4|one|two|three|four|i{{1,3}}|iv)\b)\S.*?){_END}$", re.I)  # not "type 2 diabetes"
_NAMES_A_PLACE = re.compile(r"\b(?:in|into|on|to) (?:the |my )?\w+(?: \w+)?\W*$", re.I)


@dataclass
class App:
    name: str
    at: float


def used(name: str) -> Optional[App]:
    return App(name.strip().lower(), time.monotonic()) if (name or "").strip() else None


def order(text: str, last: Optional[App]) -> str:
    """The order with the app's name in it, or "" if this isn't about the last app."""
    said = " ".join((text or "").split())
    if last is None or time.monotonic() - last.at > LONG:
        return ""
    m = _ABOUT_IT.match(said)
    if m:
        do = m.group("do").lower()
        return f"{'save' if do == 'save' else 'close'} {last.name}"
    m = _IN_IT.match(said)
    if m:
        return f"{m.group('do').lower()} {m.group('what')} in {last.name}"
    m = _TYPE.match(said)
    if m and last.name == "notepad" and not _NAMES_A_PLACE.search(said):
        return f"type {m.group('what')} in notepad"
    return ""
