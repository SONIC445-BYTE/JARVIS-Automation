"""Voice commands for the practice OPD list (AgentCore/hospital/opd_queue.py).
Invented patients only. Every change is an event and can be undone, so none of
them asks first, except starting again when a list is already open."""
from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Callable, List, Optional

from .base import Skill, SkillResult, audit_skill
from .reminders import _NUMW, parse_when
from .spoken import normalize

_NUMBER = r"(?:\d+|(?:(?:twenty|thirty|forty|fifty)[ -]?)?(?:one|two|three|four|five|six|seven|eight|nine)|ten|eleven|twelve)"
_ONE = rf"(?:(?:this |the )?patient|token (?:number )?(?P<token>{_NUMBER}))"
_LIST = r"(?:(?:practice|o\.? ?p\.? ?d\.?) )+(?:(?:patient )?(?:queue|cue|q|list|screen))|(?:patient |practice )(?:queue|cue|q|list)|(?:queue|cue|q)"
#: "... in Notepad" at the end is a note for Notepad, whoever it is about.
_NOTE = re.compile(rf"^(?!.*\b(?:in|into|on|to) (?:the |my )?(?:notepad|note pad|(?:text )?editor)\W*$)(?:(?:please )?(?:add |make |take |write )?(?:a )?)note (?:for|on|about) (?:this patient|token (?:number )?(?P<token>{_NUMBER}))\s*[:,]?\s+(?:that )?"
                   r"(?P<note>\S.*)$", re.I | re.S)


#: Whose appointment: "this patient", "him", "token 5", "token 5's appointment".
_WHOSE = rf"(?:(?:this |the )?patient|him|her|them|token (?:number )?(?P<token>{_NUMBER}))(?:'s)?(?: appointment)?"
_AT = rf"(?:(?:12 |twelve )?(?:noon|midday)|(?:(?:half|quarter) past |quarter to )?{_NUMW}(?:[\s-]+{_NUMW}){{0,2}}(?:\s*o'?\s*clock)?(?:\s*[ap]\s*\.?\s*m\b\.?)?)"
_LONG = rf"(?:half an hour|an? hour and a half|\d+\.5 hours?|{_NUMW}(?: hours?)? and a half(?: hours?)?|{_NUMW} (?:hours?|hrs?) (?:and )?{_NUMW}(?:[\s-]+{_NUMW})? (?:minutes?|mins?)|(?:an?|{_NUMW}(?:[\s-]+{_NUMW})?)\s+(?:minutes?|mins?|hours?|hrs?))"


def time_said(how: str, words: str, now: datetime, booked: Optional[datetime]) -> Optional[datetime]:
    """"to 3 pm", "in half an hour", "by 30 minutes" (later than the time it had, if any)."""
    words = re.sub(r"\bhalf an hour\b", "30 minutes", words.strip().lower())
    words = re.sub(r"^an? hour and a half$", "one and a half hours", re.sub(r"^(\d+)\.5 hours?$", r"\1 and a half hours", words))
    parts = re.fullmatch(rf"({_NUMW}(?:[\s-]+{_NUMW})?)(?:(?: hours?| hrs?)? and a half(?: hours?| hrs?)?| (?:hours?|hrs?) (?:and )?({_NUMW}(?:[\s-]+{_NUMW})?) (?:minutes?|mins?))", words)
    if parts:  # "one and a half hours", "2 hours 30 minutes"
        whole, rest = (time_said("in", f"{n} {unit}", now, None) if n else now + timedelta(minutes=30) for n, unit in ((parts[1], "hours"), (parts[2], "minutes")))
        return whole and rest and (max(booked or now, now) if how == "by" else now).replace(second=0, microsecond=0) + (whole - now) + (rest - now)
    if re.search(r"\b(?:minutes?|mins?|hours?|hrs?)$", words):
        later = parse_when(normalize(f"in {words}"), now)
        return later and max(booked or now, now).replace(second=0, microsecond=0) + (later - now) if how == "by" else later
    part = re.match(r"(half past|quarter past|quarter to) (.+)$", words)
    if part:
        # The minutes first: "half past 3 pm" at ten past three is still today.
        hour = re.fullmatch(r"at (\d{1,2}) ?([ap])m", normalize("at " + part.group(2)))
        if not hour or not 1 <= int(hour[1]) <= 12:
            return None
        minutes = (int(hour[1]) % 12 + (12 if hour[2] == "p" else 0)) * 60 + {"half past": 30, "quarter past": 15, "quarter to": -15}[part.group(1)]
        return now.replace(hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=minutes % (24 * 60))  # quarter to 12 am is tonight
    return parse_when(normalize("at " + re.sub(r"^(?:12 |twelve )?(?:noon|midday)$", "12 pm", words)), now)


def make_skills(queue=None, screen=None, clock: Callable[[], datetime] = datetime.now) -> List[Skill]:
    from AgentCore.hospital import opd_queue
    if screen is None:
        from AgentCore.hospital import opd_screen as screen

    def q():
        return queue or opd_queue.OpdQueue(clock=clock)

    def on_the_screen(book) -> str:
        """Shows the list as it is on the disk. "" or what is wrong with the screen;
        that never means that the change wasn't saved."""
        from AgentCore.event_log import Damaged
        try:
            events = book.log.events()
            screen.write(events, book.patients(), book.log.path.parent)
            if screen.is_open() and screen.shows(len(events)) is False:
                return " The list on the screen hasn't changed yet."
            return ""
        except Damaged:
            return " That was saved, but the record was changed outside JARVIS just now, so please check the list."
        except OSError as e:
            return f" That is saved, but I couldn't update the list on the screen ({type(e).__name__})."

    def do(action: str, run) -> SkillResult:
        from AgentCore.event_log import Damaged, SaveUnknown
        try:
            book = q()
            say, changed = run(book)
        except Damaged:
            return SkillResult("The practice list's record was changed outside JARVIS, so I won't use it. Say 'start the practice queue' to begin a new one.", ok=False)
        except SaveUnknown as e:
            return SkillResult(f"The disk had a problem ({e}), so I can't tell whether that was saved. Say 'who is next' and check before you go on.", ok=False)
        except OSError as e:
            return SkillResult(f"I couldn't save that ({type(e).__name__}), so nothing has changed.", ok=False)
        warning = audit_skill("practice_opd", action, "practice_opd", action, ok=True) if changed else ""
        return SkillResult(say + (on_the_screen(book) if changed else ""), ok=changed or action == "ask", audit_warning=warning)

    def token(m) -> Optional[int]:
        said = m.groupdict().get("token")
        return int(normalize(said.replace("-", " "))) if said else None

    def start(m, text):
        from AgentCore.event_log import Damaged
        try:
            busy = [p for p in q().patients() if p["state"] != opd_queue.DONE]
        except Damaged:
            return SkillResult("The practice list's record was changed outside JARVIS. Put it aside, keep it, and begin a new one? Say yes or no.",
                               confirm=lambda: do("start", lambda b: (b.log.set_aside(), b.start())[1]))
        if busy:
            return SkillResult(f"A practice list is open with {len(busy)} patients not finished. Close it and start again? Say yes or no.",
                               confirm=lambda: do("start", lambda b: b.start()))
        return do("start", lambda b: b.start())

    def show(m, text):
        from AgentCore.event_log import Damaged
        try:
            book = q()
            events, where = book.log.events(), book.log.path.parent
            if not events:
                return SkillResult(opd_queue.NO_LIST, ok=False)
            screen.write(events, book.patients(), where)
        except Damaged:
            return do("ask", lambda b: (b.who(), False))  # says so
        except OSError as e:
            return SkillResult(f"I couldn't write the list's page ({type(e).__name__}).", ok=False)
        if not screen.is_open() and not screen.open_window(where):
            return SkillResult("I can't open the list's window on this computer.", ok=False)
        seen = screen.shows(len(events), 15.0)
        return SkillResult("The practice list is on the screen." if seen else
                           "I opened the practice list, but I can't see it on the screen.", ok=seen is not False, verified=seen)

    def note(m, text):
        words = _NOTE.match(text.strip())  # the person's own words: "seven" stays "seven"
        return do("note", lambda b: b.note((words or m).group("note").strip(), token(m)))

    def book(m, text):
        how = (m.group("how") or "at").lower()
        return do("book", lambda b: b.book(token(m), lambda booked: time_said(how, m.group("when"), clock(), booked)))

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
        Skill("opd_book", [rf"^(?:please )?(?:push|move|shift|postpone|delay|reschedule|book|put) {_WHOSE} (?:back )?(?P<how>to|till|until|for|at|by|in) (?P<when>{_AT}|{_LONG})(?: please| today)*[.!]?$",
                           rf"^(?:please )?(?:give|make|fix|book) (?:{_WHOSE} )?an appointment (?P<how>at|for|in) (?P<when>{_AT}|{_LONG})(?: please| today)*[.!]?$",
                           rf"^(?:please )?(?:make|fix|book) an appointment (?:for|with) {_WHOSE} (?P<how>at|for|in) (?P<when>{_AT}|{_LONG})(?: please| today)*[.!]?$"], book, changes_state=True),
        Skill("opd_unbook", [rf"^(?:cancel|remove|drop) (?:the )?appointment (?:of|for) {_WHOSE}[.!]?$", rf"^(?:cancel|remove|drop) token (?:number )?(?P<token>{_NUMBER})(?:'s)? appointment[.!]?$"],
              lambda m, text: do("unbook", lambda b: b.unbook(token(m))), changes_state=True),
        Skill("opd_appointments", [r"^(?:what(?:'s| is)|when(?:'s| is)|who(?:'s| is)) (?:my |the )?(?P<one>next) appointment\??$",
                                   r"^(?:what are|show|list|tell me|do i have)(?: me)?(?: my| the| any)? appointments(?: left)?(?: for)?(?: today)?\??$"],
              lambda m, text: do("ask", lambda b: (b.appointments(only_next=bool(m.groupdict().get("one"))), False))),
        Skill("opd_note", [_NOTE.pattern], note, changes_state=True),
        Skill("opd_undo", [r"^undo (?:the )?(?:last )?(?:patient|queue|list) change$", r"^(?:go )?back to the (?:last|previous) patient$"],
              lambda m, text: do("undo", lambda b: b.undo()), changes_state=True),
        Skill("opd_who", [r"^who(?:'s| is) (?:the )?next(?: patient)?$", r"^who is with me(?: now)?$", r"^which patient is this$",
                          r"^how many (?:patients (?:are )?(?:still )?(?:waiting|left)|(?:people )?are (?:still )?waiting)$"],
              lambda m, text: do("ask", lambda b: (b.who(), False))),
    ]
