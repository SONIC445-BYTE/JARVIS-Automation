"""Choosing by voice what JARVIS may do without asking (AgentCore/permissions.py).

  "ask me every time"               the default
  "switch to auto mode"             only after a yes
  "switch to plan only"
  "what are your permissions"
  "update your word list"           an order to connect once
  "update your words automatically" only after a yes
  "ask before updating your words" / "never update your words"

Allowing more always needs a yes. Allowing less happens at once.
"""
from __future__ import annotations

import re
from typing import List

from AgentCore import permissions, vocabulary

from .base import Skill, SkillResult, audit_skill

_GO = r"(?:please )?(?:(?:switch|change|go|set|turn|put)(?: (?:it|yourself|the agent|your permissions?|the permissions?|permissions?|the mode|mode))?(?: back)?(?: on)?(?: (?:to|in|into|on))? )?"
_AUTO = r"(?:auto|otto|automatic)"
_LIST = r"(?:(?:the|your|my) )?(?:(?:medical |medicine |drug )?(?:word ?list|words|vocabulary|dictionary|registry)|(?:list of medicines|medicine list|medicine names))"

_SAY = {
    "ask": "I say the plan, start after your yes, and ask again before every step that changes something.",
    "auto": f"I say the plan and start at once. A search goes to its website at once too. I still ask before {permissions.ALWAYS_ASKS}. Press Escape or say stop to stop me.",
    "off": "I only say the plan and do nothing.",
}
_NAME = {"ask": "ask every time", "auto": "auto", "off": "plan only"}
_WORDS = {"ask": "I ask you when the list is old, and connect only after your yes.",
          "auto": "I look on GitHub once a week by myself.", "off": "I never connect."}


def _set(what: str, choice: str, why: str, text: str) -> SkillResult:
    try:
        permissions.choose(what, choice)
        ok, error = permissions.get(what) == choice, ""
    except OSError as e:
        ok, error = False, type(e).__name__
    warn = audit_skill("permissions", f"set_{what}", choice, why, ok, error)
    if not ok:
        return SkillResult(f"I couldn't keep that choice, so nothing changed: {_NAME[permissions.get(what)]}.", ok=False, audit_warning=warn)
    return SkillResult(text, audit_warning=warn)


def _agent(choice: str):
    def handler(m, text) -> SkillResult:
        if permissions.get("agent") == choice:
            return SkillResult(f"That's already so. For jobs of several steps: {_NAME[choice]}. {_SAY[choice]}")
        done = f"Okay: {_NAME[choice]}. {_SAY[choice]}"
        if choice != "auto":
            return _set("agent", choice, text, done)
        return SkillResult(f"Auto, for jobs of several steps: {_SAY['auto']} Switch to auto? Say yes or no.",
                           confirm=lambda: _set("agent", "auto", text, "Okay, auto is on. Say 'ask me every time' to go back."))
    return handler


def _words(choice: str):
    def handler(m, text) -> SkillResult:
        if permissions.get("words") == choice:
            return SkillResult(f"That's already so. {_WORDS[choice]}")
        if choice != "auto":
            return _set("words", choice, text, f"Okay. {_WORDS[choice]}")
        return SkillResult("Then I'd look on GitHub once a week without asking. Nothing about you or a patient is sent. Allow that? Say yes or no.",
                           confirm=lambda: _set("words", "auto", text, "Okay, I'll look once a week by myself, when I start."))
    return handler


def _look() -> SkillResult:
    ok, said = vocabulary.look_now()
    return SkillResult(said, ok=ok)


def _update(m, text) -> SkillResult:
    if re.search(r"\b(?:medicine list|list of medicines)\b", text, re.I) and not re.search(r"\byour\b", text, re.I):
        # In a ward that may be a patient's list.
        return SkillResult("Do you mean my own list of medicine names? A patient's list I can't update. Shall I connect to GitHub and get the newest names? Say yes or no.",
                           confirm=lambda: _connect())
    return _connect()


def _connect() -> SkillResult:
    if vocabulary.switched_off():
        return SkillResult("Updating is switched off on this PC with JARVIS_WORDS_UPDATE, so I didn't connect.", ok=False)
    if permissions.get("words") == "off":
        return SkillResult("You told me never to connect for this. Connect to GitHub just this once? Say yes or no.", confirm=_look)
    return _look()


def _age(m, text) -> SkillResult:
    return SkillResult(f"{vocabulary.age()} {_WORDS[permissions.get('words')]}")


def _show(m, text) -> SkillResult:
    agent, words = permissions.get("agent"), permissions.get("words")
    return SkillResult(f"For jobs of several steps: {_NAME[agent]}. {_SAY[agent]} For the medicine list: {_WORDS[words]}")


def make_skills() -> List[Skill]:
    return [
        Skill("permissions_show", [
            r"^(?:what|which) (?:mode|permissions?(?: mode)?) (?:are you (?:in|on)|is on|do you have|have you got)(?: now)?\??$",
            r"^(?:what(?:'s| is| are)|show|tell)(?: me)? (?:your|the) (?:permissions?|permission (?:mode|settings?))\??$",
            r"^are you (?:in|on) (?:auto|automatic)(?: mode)?\??$",
        ], _show),
        Skill("permissions_ask", [
            r"^(?:please )?(?:always )?ask (?:me )?(?:every ?time|each time|always|first|before (?:every|each) (?:step|thing|action))[.!]?$",
            rf"^{_GO}(?:the )?ask(?:ing)?(?: me)?(?: every ?time| each time| first)?(?: mode| permission)[.!]?$",
            r"^(?:please )?(?:switch|change|go|set)(?: (?:it|yourself|the agent|your permissions?|the permissions?|permissions?|the mode))?(?: back)? to ask(?:ing)?(?: me)?(?: every ?time| each time| first)?[.!]?$",
            rf"^(?:please )?(?:turn off|switch off|stop|leave|exit|disable) (?:the )?{_AUTO}(?: mode| permissions?)[.!]?$",
            rf"^(?:please )?(?:turn|switch) (?:the )?{_AUTO}(?: mode| permissions?)? off[.!]?$",
            r"^(?:please )?(?:turn on|switch on|start) the agent(?: mode)?[.!]?$",
        ], _agent("ask"), changes_state=True),
        Skill("permissions_auto", [
            rf"^{_GO}{_AUTO}(?: mode| permissions?)[.!]?$",
            rf"^(?:please )?(?:switch|change|go|set)(?: (?:it|yourself|the agent|your permissions?|the permissions?|permissions?|the mode))? to {_AUTO}[.!]?$",
            rf"^(?:please )?(?:turn|switch) (?:the )?{_AUTO}(?: mode| permissions?)? on[.!]?$",
            r"^(?:please )?(?:don't|do not|stop) ask(?:ing)?(?: me)? every ?time[.!]?$",
        ], _agent("auto"), changes_state=True),
        Skill("permissions_plan", [
            rf"^{_GO}(?:the )?plan(?:ning)? only(?: mode)?[.!]?$",
            r"^(?:please )?only (?:say|tell me) the plan[.!]?$",
            r"^(?:please )?(?:turn off|switch off|stop) the agent(?: mode)?[.!]?$",
        ], _agent("off"), changes_state=True),
        Skill("words_auto", [
            rf"^(?:please )?(?:always )?(?:update|refresh|renew) {_LIST} (?:automatically|by yourself|every week|weekly|on your own|without asking)[.!]?$",
        ], _words("auto"), changes_state=True),
        Skill("words_ask", [
            rf"^(?:please )?(?:always )?ask (?:me )?(?:before|to) (?:you )?(?:updat(?:e|ing)|refresh(?:ing)?|renew(?:ing)?) {_LIST}[.!]?$",
        ], _words("ask"), changes_state=True),
        Skill("words_never", [
            rf"^(?:please )?(?:never|don't|do not|stop) (?:updat(?:e|ing)|refresh(?:ing)?|renew(?:ing)?) {_LIST}[.!]?$",
        ], _words("off"), changes_state=True),
        Skill("words_update", [
            rf"^(?:please )?(?:update|refresh|renew) {_LIST}(?: now| from github| online)*[.!]?$",
            rf"^(?:please )?(?:get|fetch|download|look for|check for) (?:the |a )?(?:newest|latest|new|newer) {_LIST.replace('(?:(?:the|your|my) )?', '', 1)}(?: from github| online| now)*[.!]?$",
        ], _update, changes_state=True),
        Skill("words_age", [
            rf"^how (?:old|new|recent) (?:is|are) {_LIST}\??$",
            rf"^when (?:was|were|did you) (?:last )?(?:update )?{_LIST}(?: (?:last )?updated)?\??$",
        ], _age),
    ]
