"""Voice commands for the practice OPD list (AgentCore/hospital/opd_queue.py).
Invented patients only. Every change is an event and can be undone, so none of
them asks first, except starting again when a list is already open."""
from __future__ import annotations

import re
from typing import List, Optional

from .base import Skill, SkillResult, audit_skill
from .spoken import normalize

_NUMBER = r"(?:\d+|(?:(?:twenty|thirty|forty|fifty)[ -]?)?(?:one|two|three|four|five|six|seven|eight|nine)|ten|eleven|twelve)"
_ONE = rf"(?:(?:this |the )?patient|token (?:number )?(?P<token>{_NUMBER}))"
_LIST = r"(?:(?:practice|o\.? ?p\.? ?d\.?) )+(?:(?:patient )?(?:queue|cue|q|list|screen))|(?:patient |practice )(?:queue|cue|q|list)|(?:queue|cue|q)"
_NOTE = re.compile(rf"^(?:(?:please )?(?:add |make |take |write )?(?:a )?)note (?:for|on|about) {_ONE}\s*[:,]?\s+(?:that )?(?P<note>\S.*)$", re.I | re.S)


def make_skills(queue=None, screen=None) -> List[Skill]:
    from AgentCore.hospital import opd_queue
    if screen is None:
        from AgentCore.hospital import opd_screen as screen

    def q():
        return queue or opd_queue.OpdQueue()

    def do(action: str, run) -> SkillResult:
        from AgentCore.event_log import Damaged
        warning = ""
        try:
            book = q()
            say, changed = run(book)
            if changed:
                warning = audit_skill("practice_opd", action, "practice_opd", action, ok=True)
                events = book.log.events()  # read back from the disk: what is said is what is saved
                screen.write(events, book.patients(), book.log.path.parent)
                if screen.is_open() and screen.shows(len(events)) is False:
                    say += " The list on the screen hasn't changed yet."
            return SkillResult(say, ok=changed or action == "ask", audit_warning=warning)
        except Damaged:
            return SkillResult("The practice list's record was changed outside JARVIS, so I won't use it.", ok=False)
        except OSError as e:
            return SkillResult(f"I couldn't save that ({type(e).__name__}), so please check the list before you go on.", ok=False)

    def token(m) -> Optional[int]:
        said = m.groupdict().get("token")
        return int(normalize(said.replace("-", " "))) if said else None

    def start(m, text):
        from AgentCore.event_log import Damaged
        try:
            busy = [p for p in q().patients() if p["state"] != opd_queue.DONE]
        except Damaged:
            busy = []  # `do` says it
        if busy:
            return SkillResult(f"A practice list is open with {len(busy)} patients not finished. Close it and start again? Say yes or no.",
                               confirm=lambda: do("start", lambda b: b.start()))
        return do("start", lambda b: b.start())

    def show(m, text):
        book = q()
        patients = book.patients()
        if not patients:
            return SkillResult(opd_queue.NO_LIST, ok=False)
        events, where = book.log.events(), book.log.path.parent
        screen.write(events, patients, where)
        if not screen.is_open() and not screen.open_window(where):
            return SkillResult("I can't open the list's window on this computer.", ok=False)
        seen = screen.shows(len(events), 15.0)
        return SkillResult("The practice list is on the screen." if seen else
                           "I opened the practice list, but I can't see it on the screen.", ok=seen is not False, verified=seen)

    def note(m, text):
        words = _NOTE.match(text.strip())  # the person's own words: "seven" stays "seven"
        return do("note", lambda b: b.note((words or m).group("note").strip(), token(m)))

    move = lambda why, to, say: lambda m, text: do(why, lambda b: b.move(why, to, token(m), say))
    return [
        Skill("opd_start", [rf"^(?:start|begin|make|open) (?:a |the )?new (?:{_LIST})$", rf"^(?:start|begin) (?:a |the )?(?:{_LIST})$"], start, changes_state=True),
        Skill("opd_show", [rf"^(?:show|open|bring up|display)(?: me)?(?: the| my)? (?:{_LIST})(?: on (?:the )?screen)?$"], show),
        Skill("opd_next", [r"^(?:please )?(?:(?:call|send|bring)(?: in)? )?(?:the )?next patient(?: in)?(?: please)?$"],
              lambda m, text: do("next", lambda b: b.next()), changes_state=True),
        Skill("opd_call", [rf"^(?:call|bring|send)(?: in)? token (?:number )?(?P<token>{_NUMBER})(?: in)?$"],
              lambda m, text: do("call", lambda b: b.call(token(m))), changes_state=True),
        Skill("opd_away", [rf"^{_ONE} (?:is |has )?(?:not (?:here|come|present)|absent|missing)$", rf"^skip {_ONE}$"],
              move("away", opd_queue.AWAY, "Token {t} is marked not here."), changes_state=True),
        Skill("opd_tests", [rf"^send {_ONE} for (?:the |some )?tests?$", rf"^{_ONE} (?:is |has )?gone for (?:the |some )?tests?$"],
              move("tests", opd_queue.TESTS, "Token {t} is marked as gone for tests. I haven't ordered anything."), changes_state=True),
        Skill("opd_back", [rf"^{_ONE} (?:is |has )?(?:come )?(?:back|here now|returned)(?: from (?:the )?tests?)?$"],
              move("back", opd_queue.WAITING, "Token {t} is waiting again."), changes_state=True),
        Skill("opd_done", [rf"^(?:i am |i'm )?(?:done|finished) with {_ONE}$", rf"^finish {_ONE}$", rf"^{_ONE} is (?:done|finished)$"],
              move("done", opd_queue.DONE, "Token {t} is done."), changes_state=True),
        Skill("opd_note", [_NOTE.pattern], note, changes_state=True),
        Skill("opd_undo", [r"^undo (?:the )?(?:last )?(?:patient|queue|list) change$", r"^(?:go )?back to the (?:last|previous) patient$"],
              lambda m, text: do("undo", lambda b: b.undo()), changes_state=True),
        Skill("opd_who", [r"^who(?:'s| is) (?:the )?next(?: patient)?$", r"^who is with me(?: now)?$", r"^which patient is this$",
                          r"^how many (?:patients (?:are )?(?:still )?(?:waiting|left)|(?:people )?are (?:still )?waiting)$"],
              lambda m, text: do("ask", lambda b: (b.who(), False))),
    ]
