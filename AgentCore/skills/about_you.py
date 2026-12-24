"""Voice commands for what JARVIS remembers about the person (AgentCore/about_you.py).

  "call me Doctor Ayan"   "my city is Jhargram"   "when I say browser, I mean Chrome"
  "what do you remember about me"   "forget my city"   "forget everything about me"
  "good morning"
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Callable, List

from AgentCore import about_you as A
from AgentCore import jobs as J

from .base import Skill, SkillResult, audit_skill

_CANT = "I can't get at what I remember on this PC, so nothing has changed."
_NAME = r"(?P<name>(?:(?:doctor|dr\.?|professor|sister|mr\.?|mrs\.?|ms\.?) )?[a-z][a-z'-]+(?: [a-z][a-z'-]+){0,2})"
#: "Call me back", "call me when he is here", "call me Ram has fever": no names. What is
#: left is still asked about before it is kept.
_NO_NAME = r"(?!(?:back|later|when|if|at|on|in|after|before|tomorrow|today|tonight|again|now|a|an|the|for|from|please|as|and|or|not|tired|sick|ill|sorry|here|ready|busy|because|once|soon|until|unless|while|whenever|that|this|it|to|up|over|out|off|him|her|them|maybe|who|what|which|your|my|his|by|with)\b)" \
           r"(?!.*\b(?:is|are|was|has|have|had|will|can|fell|came|needs?|wants?|arrives?|bed|ward|patient|fever|pain)\b)"
_NO_CITY = r"(?!.*\b(?:the|a|an|with|next|near|beside|behind|bed|ward|room|icu|opd|hospital|patient|trouble|meeting|under|on|at|not|very|so|too|full|empty|big|small|far|here)\b)"


#: Words for a kind of app, not for one app: here the person may say which.
_KINDS = {"browser", "web browser", "editor", "text editor", "mail", "email", "music", "chat", "video", "videos", "files", "code", "terminal", "maps", "calendar", "notes"}


def _big(name: str) -> str:
    return " ".join({"dr": "Dr", "dr.": "Dr"}.get(w.lower(), w[:1].upper() + w[1:]) for w in name.split())


def make_skills(clock: Callable[[], datetime] = datetime.now) -> List[Skill]:
    you, jobs, made = A.AboutYou(), J.Jobs(), []

    def router():
        if not made:
            from AgentCore.intent_router import IntentRouter
            made.append(IntentRouter())
        return made[0]

    def careful(handler):
        def run(m, text) -> SkillResult:
            try:
                return handler(m, text)
            except J.CantKeep:
                return SkillResult(_CANT, ok=False)
        return run

    def keep(what: str, value: str, say: str) -> SkillResult:
        ok = you.keep(what, value)
        warn = audit_skill("about_you", "keep", what.split(":")[0], "remember", ok, "" if ok else "not_kept")
        return SkillResult(say if ok else _CANT, ok=ok, audit_warning=warn)

    def careful_keep(what: str, value: str, say: str) -> SkillResult:
        try:
            return keep(what, value, say)
        except J.CantKeep:
            return SkillResult(_CANT, ok=False)

    def call_me(m, text):
        name, old = _big(re.sub(r"(?: (?:please|thanks|thank you))+$", "", m.group("name"), flags=re.I)), you.get("name")
        return SkillResult(f"Shall I call you {name}{f' instead of {old}' if old and old != name else ''}? Say yes or no.", confirm=lambda: careful_keep("name", name, f"Okay, {name}."))

    def my_city(m, text):
        city, old = _big(m.group("city").strip(" .")), you.get("city")
        return SkillResult(f"Shall I remember {city} as your city{f' instead of {old}' if old and old != city else ''}? When you ask for the weather, only this name goes to the weather service. Say yes or no.",
                           confirm=lambda: careful_keep("city", city, f"Okay. When you ask for the weather without a place, I'll look for {city}."))

    def my_word(m, text):
        from AgentCore import agent_loop
        word, app = J.key(m.group("word")), m.group("app").strip(" .")
        if not word or len(word.split()) > 3:
            return SkillResult("That word is too long. One to three words, please.", ok=False)
        if word not in _KINDS and (word in agent_loop._aliases() or agent_loop._full_app_name(" " + word)):
            return SkillResult(f"'{word}' is already the name of an app, so I left it as it is.", ok=False)
        # "Close it", "close tab", "start the practice queue" must go on meaning what they do.
        if A.ALWAYS_MINE.search(word) or word not in _KINDS and A.already_an_order(word, router()):
            return SkillResult(f"With '{word}' I already do something else, so I left it as it is.", ok=False)
        if app.lower() not in agent_loop._aliases() and not agent_loop._full_app_name(" " + app):
            return SkillResult(f"I don't know an app called {app} on this PC, so I haven't kept that.", ok=False)
        return keep(f"word:{word}", _big(app), f"Okay. When you say 'open {word}', I'll open {_big(app)}.")

    def show(m, text):
        out = A.everything(you, jobs)
        if not out:
            return SkillResult("I don't remember anything about you. You can say 'call me' and your name, or 'my city is' and the place.")
        return SkillResult(f"I remember this about you: {'; '.join(out)}. Reminders, the practice lists and the record of what I did are kept apart from this. Say 'forget' and what, or 'forget everything about me'.")

    def forget_one(m, text):
        what = m.group("what").lower()
        key = {"name": "name", "city": "city", "place": "city"}.get(what) or f"word:{J.key(m.groupdict().get('word') or '')}"
        keys = [key]
        if what == "button":  # the same word may be known in several programs
            keys = [k[4:] for k in you.all() if k.startswith("you:button:") and k.split(":", 3)[3] == J.key(m.group("word"))]
        if not keys or f"you:{keys[0]}" not in you.all():
            return SkillResult("I don't remember that, so there is nothing to forget.", ok=False)
        ok = all([you.forget(k) for k in keys])
        warn = audit_skill("about_you", "forget", keys[0].split(":")[0], "forget", ok, "" if ok else "not_forgotten")
        return SkillResult("Okay, I've forgotten it." if ok else _CANT, ok=ok, audit_warning=warn)

    def forget_all(m, text):
        out = A.everything(you, jobs)
        if not out:
            return SkillResult("I don't remember anything about you, so there is nothing to forget.")

        def gone() -> SkillResult:
            try:
                ok = you.forget_everything() and not A.everything(you, jobs)
            except J.CantKeep:
                ok = False
            warn = audit_skill("about_you", "forget", "everything", "forget everything", ok, "" if ok else "not_forgotten")
            return SkillResult("Okay, I've forgotten all of it." if ok else _CANT, ok=ok, audit_warning=warn)
        return SkillResult(f"Forget all of this? {'; '.join(out)}. It can't be brought back. Say yes or no.", confirm=gone)

    def greet(m, text):
        hour, name = clock().hour, A.name()
        said = m.group("part") or ""
        part = said.lower() if said else "good morning" if 4 <= hour < 12 else "good afternoon" if hour < 17 else "good evening"
        return SkillResult(f"{part[:1].upper()}{part[1:]}{', ' + name if name else ''}.")

    def who(m, text):
        name = A.name()
        return SkillResult(f"I call you {name}." if name else "I don't know. Say 'call me' and your name.")

    return [
        Skill("about_name", [rf"^(?:please )?(?:call me|my name is) {_NO_NAME}{_NAME}(?: please)?$"], careful(call_me), changes_state=True),
        Skill("about_city", [rf"^(?:my (?:home )?(?:city|town) is|i live in) {_NO_CITY}(?P<city>[a-z][a-z'-]+(?: [a-z][a-z'-]+){{0,2}})$"], careful(my_city), changes_state=True),
        Skill("about_word", [r"^(?:when(?:ever)? i say|by|with) (?P<word>[a-z][\w ]{1,30}?),? i mean (?P<app>[\w][\w .+-]{1,40})$"], careful(my_word), changes_state=True),
        Skill("about_show", [r"^what do you (?:remember|know|have) (?:about|on|of) me\??$", r"^(?:show|tell)(?: me)? what you (?:remember|know) about me$"], careful(show)),
        Skill("about_forget", [r"^(?:please )?forget my (?P<what>name|city|place)$", r"^(?:please )?forget (?:my|the) (?P<what>word|button) (?P<word>[\w ]{2,40})$"], careful(forget_one), changes_state=True),
        Skill("about_forget_all", [r"^(?:please )?(?:forget|delete) (?:everything|all)(?: that)?(?: you (?:remember|know))? about me$"], careful(forget_all), changes_state=True),
        Skill("greet", [r"^(?:(?P<part>good (?:morning|afternoon|evening))|hello|hi|hey|namaste|namaskar)(?: jarvis)?$"], greet),
        Skill("about_who", [r"^(?:what(?:'s| is) my name|who am i)\??$"], careful(who)),
    ]
