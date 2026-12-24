"""What JARVIS remembers about the person at this PC, and shows when asked
(blueprint, "Visible Memory": what is kept, since when, and how to delete it).

A closed list on purpose, so that nothing about a patient can slip in:

  name   what to call you            "call me Doctor Ayan"   (asked before it is kept)
  city   for the weather             "my city is Jhargram"   (asked before it is kept)
  word   your own word for an app    "when I say browser, I mean Chrome"
  button which button you mean        shown with one click, after a yes (show_me.py)

and the jobs with a name (AgentCore/jobs.py). Each is kept only after it was said, as
an order, by voice at this PC, and can be shown and forgotten. Nothing is guessed from
what somebody does. Kept encrypted beside the jobs, in ~/.jarvis/memory.
"""
from __future__ import annotations

import re
import time
from datetime import datetime
from typing import Dict, List, Optional

from AgentCore import jobs as J

#: Never a word of the person's own: "close it" is about the app that was just used.
ALWAYS_MINE = re.compile(r"\b(?:it|this|that|them|these|those|file|window|tab|page|app|note|job|bed|patient|list|board|queue|reminders?)\b", re.I)
_ORDER = r"(?:please )?(?:open|launch|start|close|quit|exit|switch to|go to|bring up|minimi[sz]e|maximi[sz]e)"


class AboutYou:
    def __init__(self, store=None):
        self._jobs = J.Jobs(store)

    def all(self) -> Dict[str, dict]:
        """"name", "city", "word:browser" -> {"is": ..., "since": ...}"""
        return self._jobs.kept("you")

    def get(self, what: str) -> str:
        return str((self.all().get(f"you:{what}") or {}).get("is", ""))

    def keep(self, what: str, value: str) -> bool:
        self._jobs.write(f"you:{what}", {"is": value, "since": time.time()}, "you")
        return self.get(what) == value

    def forget(self, what: str) -> bool:
        return self._jobs.remove(f"you:{what}") and not self.get(what)

    def forget_everything(self) -> bool:
        """These, the jobs, the counts of repeated jobs, the steps of the last minutes, and
        damaged files that were put aside: they may hold the same."""
        gone = self._jobs.clear()
        J._last[:] = [0.0, []]
        for f in J.folder().glob("memory_store.json.damaged-*"):
            try:
                f.unlink()
            except OSError:
                gone = False
        return gone

    def words(self) -> Dict[str, str]:
        return {k.split(":", 2)[2]: v["is"] for k, v in self.all().items() if k.startswith("you:word:")}


def _button_key(program: str, spoken: str) -> str:
    return f"button:{program}:{J.key(spoken)}"


def keep_button(program: str, spoken: str, name: str) -> bool:
    """In this program, what the person calls `spoken` is the button `name` (platform_adapters/show_me.py)."""
    if not program or not J.key(spoken):  # "ok" and "now" have no key: they would all be one button
        return False
    try:
        return AboutYou().keep(_button_key(program, spoken), name)
    except J.CantKeep:
        return False


def button(program: str, spoken: str) -> str:
    try:
        return AboutYou().get(_button_key(program, spoken)) if program and J.key(spoken) else ""
    except J.CantKeep:
        return ""


def city() -> str:
    try:
        return AboutYou().get("city")
    except J.CantKeep:
        return ""


def name() -> str:
    try:
        return AboutYou().get("name")
    except J.CantKeep:
        return ""


def in_your_words(text: str, words: Optional[Dict[str, str]] = None) -> str:
    """"Open the browser" -> "open Chrome", in orders for an app only: "type open the
    browser" is a note and stays."""
    from AgentCore import agent_loop
    words = AboutYou().words() if words is None else words
    if not words:
        return text
    own = re.compile(rf"^(?P<do>{_ORDER}) (?:my |the )?(?P<word>{'|'.join(re.escape(w) for w in sorted(words, key=len, reverse=True))})(?P<end>(?: please| now)?[.!]?)$", re.I)

    def one(step: str) -> str:
        return own.sub(lambda m: f"{m['do']} {words[m['word'].lower()]}{m['end']}", step.strip())
    steps = agent_loop.split_steps(text) if agent_loop.is_multi_step(text) else [text]
    said = [one(s) for s in steps]
    return text if said == [s.strip() for s in steps] else " and then ".join(said)


def already_an_order(word: str, router) -> bool:
    """Does "close <word>" do something of its own, like "close tab"? "Close pad" is only the
    general order to close something called pad, just as for a word that means nothing."""
    def what(order: str):
        got = router.classify(order)
        does = (got.extracted_entities or {}).get("resolved_intent")
        return got.handler, (got.extracted_entities or {}).get("skill"), getattr(does, "adapter", None), str(getattr(does, "command", getattr(does, "action", None)))
    return any(what(f"{do} {the}{word}") != what(f"{do} {the}zorblax") for do in ("open", "start", "close", "go to", "show") for the in ("", "the "))


def since(stamp: float) -> str:
    d = datetime.fromtimestamp(stamp)
    return f"since {d.day} {d:%B}"


def everything(you: AboutYou, jobs: "J.Jobs") -> List[str]:
    """Said one by one: what is kept about the person."""
    kept, out = you.all(), []
    if "you:name" in kept:
        out.append(f"I call you {kept['you:name']['is']}, {since(kept['you:name']['since'])}")
    if "you:city" in kept:
        out.append(f"your city is {kept['you:city']['is']}, for the weather, {since(kept['you:city']['since'])}")
    for word, app in sorted(you.words().items()):
        out.append(f"when you say '{word}' you mean {app}")
    for k, v in sorted(kept.items()):
        if k.startswith("you:button:"):
            _, _, program, spoken = k.split(":", 3)
            out.append(f"in {program}, '{spoken}' is the button '{v['is']}'")
    names = [f"'{j.name}'" for j in jobs.all()]
    if names:
        out.append(f"{len(names)} job{'s' if len(names) > 1 else ''}: {', '.join(names)}")
    n = len(jobs.kept("often"))
    if n:
        out.append(f"how often you had the same steps done, for {n} job{'s' if n > 1 else ''}, as a number without the words")
    return out
