""""Open Notepad." ... "Type the patient is stable." ... "Save it." ... "Close it."

Each sentence used to stand alone, so "save it" meant nothing. JARVIS now remembers
which app it last worked in, for three minutes, and an order that says "it" (or a
"type ..." without an app, after Notepad) is read as the same order with the name in
it. The order then goes the usual way, with its usual checks and questions; closing
asks first, because "it" may not be what the person means. A sentence that names a
place itself, or holds other orders, keeps them.

Nothing is guessed: no app in the last three minutes, or other words, and the
sentence stays as it was."""
from __future__ import annotations

import re
import time
from dataclasses import dataclass
from typing import List, Optional, Tuple

LONG = 180.0  # seconds
_END = r"(?: (?:please|for me|now|thanks|thank you))*[.!]?"
_ABOUT_IT = re.compile(rf"^(?:(?:can|could) you |please )?(?P<do>close|quit|exit|save) (?:it|this|that){_END}$", re.I)
_IN_IT = re.compile(rf"^(?P<do>type|write|press|click|tap) (?P<what>\S.*?) (?:in|into|on) (?:it|there){_END}$", re.I)
_TYPE = re.compile(rf"^(?:type|write) (?P<what>(?!down\b|(?:1|2|3|4|one|two|three|four|i{{1,3}}|iv)\b)\S.*?){_END}$", re.I)  # not "type 2 diabetes"
_NOT_A_NAME = r"(?:(?:much|many|little|soon|well|needed|necessary|required)\b|(?:possible|before|usual)\W*$)"
_THE_NOTE = r"(?:it|this|that|the (?:note|file|document))"
#: An order about the note itself at the very end: "... and save it as fever note". The
#: words before it are as many as possible, so the last order is found first.
_LAST_ORDER = re.compile(rf"^(?P<words>.*[^\s,](?<!\sand)(?<!\sthen))(?:\s*,?\s+and(?: then)?\s|\s*,?\s+then\s|\s*,(?: and\s)?)\s*(?:(?:please|also|kindly) )*"
                         rf"(?P<do>save(?: {_THE_NOTE})?(?P<name>(?:(?<=save) as|(?<!save) (?:as|to)) (?!{_NOT_A_NAME})\S.*?)?|(?:close|quit|exit) {_THE_NOTE}){_END}$", re.I)
#: What still sounds like an order about the note, in the middle of its words.
_STILL_AN_ORDER = re.compile(rf"\bsave (?:{_THE_NOTE}\b(?! as (?:needed|necessary|required|usual|before))|to (?:the |my )?\w+\W*$|as (?!{_NOT_A_NAME}))|\bclose (?:it|this|that)\s*(?:,|\band\b|\bthen\b)", re.I)


def orders_at_the_end(said: str) -> Tuple[str, List[str]]:
    """("type hello", ["save it as fever note", "close it"]) for "type hello and save it as
    fever note and close it"."""
    orders: List[str] = []
    while m := _LAST_ORDER.match(said):
        said = m["words"]
        orders.insert(0, f"save it{m['name'] or ''}" if m["do"].lower().startswith("save") else "close it")
    return said, orders


def name_with_an_order(orders: List[str]) -> bool:
    """"save as fever note and open calculator" would name the file so, and open nothing
    (review of 4392a943). "Pain, fever and cough" is a name."""
    from AgentCore import agent_loop
    names = [re.sub(r"^save it (?:as|to) ", "", o, flags=re.I) for o in orders if re.match(r"^save it (?:as|to) ", o, re.I)]
    parts = [p for n in names for p in re.split(r"\s*,\s*|\s+(?:and|then|after that)\s+", n, flags=re.I)[1:]]
    return any(agent_loop._kind(p) or agent_loop._starts_with_verb(p) or agent_loop._skill_for(p) for p in parts)


def in_doubt(said: str, steps: List[str], added: bool) -> bool:
    """May words that are about to be typed hold an order, or an order words? Then the
    person is asked before anything is typed, in auto mode too. `added`: "in notepad" was
    added here; where the person says it, it shows where the words end."""
    from AgentCore import agent_loop
    typed = [s for s in steps if re.match(r"^(?:type|write)\b", s, re.I) and (added or not agent_loop.words_end(s))]
    closes = any(re.match(rf"^(?:close|quit|exit) (?:{_THE_NOTE}|notepad)\b", s, re.I) for s in steps)
    return bool(typed) and (closes and re.search(rf"\b(?:close|quit|exit) {_THE_NOTE}\b", said, re.I) is not None or any(_STILL_AN_ORDER.search(s) for s in typed))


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
    return _note(said) if last.name == "notepad" else ""


#: Programs people name even where they aren't installed.
_PROGRAMS = {"word", "excel", "powerpoint", "outlook", "onenote", "wordpad", "paint", "chrome", "edge", "whatsapp", "telegram", "gmail"}


def _elsewhere(said: str) -> bool:
    """Does the sentence say where the words go? Then nothing is added: "type hello in
    Word", "... in notepad and then ..."."""
    from AgentCore import agent_loop
    place = re.search(r".*\b(?:in|into|on|to) (?P<name>(?:the |my )?\w+(?: \w+)?(?: \w+)?)\W*$", said, re.I)
    names = [place["name"]] if place else []
    names += [n.split(" ", 1)[1] for n in names if " " in n]  # "to mom on whatsapp"
    return agent_loop._names_an_app(said) or any(n.lower().split()[-1] in _PROGRAMS for n in names) or any(agent_loop._app_name(re.sub(r"^(?:in|into|on|to) ", "", n)) for n in names)


def _note(said: str) -> str:
    """"Type ..." after Notepad: the words go there, and only the words. The orders after
    them stay orders, cut the way "open notepad and type ..." is cut (review of 71a3a6b5:
    "type fever and then call the next patient" was written into the note, whole)."""
    from AgentCore import agent_loop
    words, last = orders_at_the_end(said)
    if name_with_an_order(last):
        words, last = said, []  # "... save it as fever note and open calculator" is cut below
    if not _TYPE.match(words) or re.search(r"\b(?:notepad|note pad|editor)\b", said, re.I) or said.lower().startswith("write") and re.search(r"\bto (?:the |my )?\w+(?: \w+)?\W*$", words, re.I):  # a letter to somebody
        return ""
    steps = agent_loop.split_steps(f"open notepad and {words}")
    if len(steps) < 2 or steps[0] != "open notepad" or not _TYPE.match(steps[1]) or _elsewhere(steps[1]):
        return ""
    first, more = orders_at_the_end(steps[1])  # "... and save it and then open calculator"
    if _STILL_AN_ORDER.search(first) or name_with_an_order([*more, *steps[2:]]):
        return ""  # "hello and save it in documents": words, or an order? Then nothing is done.
    named = [re.sub(r"^(save|close|quit|exit) (?:it|this|that)\b", r"\1 notepad", o, flags=re.I) for o in [*more, *steps[2:], *last]]
    return " and then ".join([f"type {_TYPE.match(first)['what']} in notepad", *named])
