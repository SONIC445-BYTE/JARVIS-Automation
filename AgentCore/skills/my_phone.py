"""The JARVIS app on the owner's phone (AgentCore/phone_link).

  "pair my phone"          after a yes, a code appears on this screen
  "forget my phone"        at once: it can do less, not more
  "is my phone connected"
"""
from __future__ import annotations

from typing import List

from AgentCore.phone_link import companion

from .base import Skill, SkillResult

_PHONE = r"(?:my |the |a |this |another |a new |my new )?(?:phone|mobile|mobile phone|cell ?phone)"
_NOT_READY = "The part for the phone didn't start. Please start me again."


def _pair(m, text) -> SkillResult:
    c = companion.current
    if c is None:
        return SkillResult(_NOT_READY, ok=False)

    def show() -> SkillResult:
        said = c.pair()
        return SkillResult(said, ok=said.startswith("The code"))
    before = f"It takes the place of {c.phone()}. " if c.phone() else ""
    return SkillResult("A paired phone can see what I'm doing, stop me, answer simple questions, give a few safe orders, and control a browser window. "
                       f"{before}Show the code on this screen? Say yes or no.", confirm=show)


def _forget(m, text) -> SkillResult:
    c = companion.current
    if c is None:
        return SkillResult(_NOT_READY, ok=False)
    return SkillResult("Okay, I've forgotten that phone. It can't reach me any more." if c.forget() else "No phone is paired with this PC.")


def _which(m, text) -> SkillResult:
    c = companion.current
    if c is None:
        return SkillResult(_NOT_READY, ok=False)
    if not c.phone():
        return SkillResult("No phone is paired. Say 'pair my phone' to add one.")
    return SkillResult(f"{c.phone()} is paired, and it is {'connected right now' if c.server.line is not None else 'not connected right now'}.")


def make_skills() -> List[Skill]:
    return [
        Skill("my_phone", [rf"(?:please )?(?:forget|unpair|disconnect|remove) {_PHONE}(?: from (?:jarvis|you|this pc|the pc|this computer))?[.!]?$"], _forget),
        Skill("my_phone", [rf"(?:please )?(?:pair|connect|link) {_PHONE}(?: (?:to|with) (?:jarvis|you|this pc|the pc|this computer))?[.!]?$",
                           rf"(?:please )?(?:pair|connect|link) (?:jarvis|you|this pc) (?:to|with) {_PHONE}[.!]?$"], _pair),
        Skill("my_phone", [rf"(?:is|which) {_PHONE} (?:is )?(?:paired|connected|linked)[.?]?$"], _which),
    ]
