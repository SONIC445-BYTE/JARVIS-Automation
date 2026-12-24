"""Voice commands for the practice discharge board (AgentCore/hospital/discharge_board.py).
Invented patients, or the test patients of a hospital's TEST system (read only). Every
change is an event and can be undone, so none of them asks first, except starting again
when a board is open, and a patient leaving while something is still open."""
from __future__ import annotations

import re
from datetime import datetime
from typing import Callable, List, Optional

from .base import Skill, SkillResult, audit_skill
from .opd import _NUMBER
from .spoken import normalize

_BED = rf"(?:the patient in )?bed (?:number )?(?P<bed>{_NUMBER})"
_BOARD = r"(?:practice )?discharge (?:board|list|screen)"
#: What may be said of a step; which words count for which step is in the step file.
_DONE = r"(?P<state>ready|done|finished|completed?|given|signed|written|settled|paid|approved|received|returned|cleared|explained|handed over|made|final|here|in)"
#: Who may be named, and whose step that is on the board.
_ROLES = {"doctor": "doctors?", "pharmacy": "pharmacy|pharmacist", "billing": "billing(?: desk| office)?|accounts", "insurance desk": "insurance(?: desk)?|insurer|t\\.?p\\.?a\\.?(?: desk)?",
          "nurse": "nurses?|nursing(?: staff)?", "housekeeping": "housekeeping|cleaners?", "family": "family|relatives?", "patient": "patient"}
_WHO = "(?:the )?(?P<who>" + "|".join(_ROLES.values()) + ")"


#: Who pays, as people say it.
_PAYERS = {"self": r"pay(?:s|ing) (?:cash|by (?:him|her|them)sel(?:f|ves)|(?:him|her|them)sel(?:f|ves)|privately|for (?:it|him|her)self)|(?:is )?(?:a )?(?:cash|self[- ]pay(?:ing)?|private) patient|is not insured|has no insurance",
           "insurer": r"is insured|has (?:an? |private )?insurance|(?:is )?an insured patient",
           "scheme": r"(?:is |comes )?(?:under|on|with|has) (?:a |the )?(?:government scheme|scheme|ayushman(?: bharat)?|swasthya sathi|pmjay|cghs|echs|esi)|is a (?:government )?scheme patient"}
_FROM_THERE = r"(?:the )?(?:test )?hospital(?:'s)?(?: (?:system|record|records|software))?"


def _role(said: str) -> str:
    return next(role for role, words in _ROLES.items() if re.fullmatch(words, said.strip(), re.I))


def make_skills(board=None, screen=None, clock: Callable[[], datetime] = datetime.now, client_factory: Optional[Callable] = None) -> List[Skill]:
    from AgentCore.hospital import discharge_board
    if screen is None:
        from AgentCore.hospital import discharge_screen as screen
    steps = discharge_board.read_steps()
    words = {w: s["id"] for s in steps for w in s["words"]}
    step = "(?P<step>" + "|".join(re.escape(w) for w in sorted(words, key=len, reverse=True)) + ")"

    def the_board():
        return board or discharge_board.DischargeBoard(clock=clock)

    def on_the_screen(b) -> str:
        """"" or what is wrong with the screen; that never means the change wasn't saved."""
        from AgentCore.event_log import Damaged
        try:
            events = b.log.events()
            screen.write(events, b.view(), b.log.path.parent)
            return " The board on the screen hasn't changed yet." if screen.is_open() and screen.shows(len(events)) is False else ""
        except Damaged:
            return " That was saved, but the record was changed outside JARVIS just now, so please check the board."
        except OSError as e:
            return f" That is saved, but I couldn't update the board on the screen ({type(e).__name__})."

    def do(action: str, run) -> SkillResult:
        from AgentCore.event_log import Damaged, SaveUnknown
        try:
            b = the_board()
            say, changed = run(b)
        except Damaged:
            return SkillResult("The discharge board's record was changed outside JARVIS, so I won't use it. Say 'start the practice discharge board' to begin a new one.", ok=False)
        except SaveUnknown as e:
            return SkillResult(f"The disk had a problem ({e}), so I can't tell whether that was saved. Ask what is holding that bed, and check before you go on.", ok=False)
        except OSError as e:
            return SkillResult(f"I couldn't save that ({type(e).__name__}), so nothing has changed.", ok=False)
        warning = audit_skill("practice_discharge", action, "practice_discharge", action, ok=True) if changed else ""
        # "Beds 4 and 5 can go home", and bed 4 was already said: that needn't stop bed 5.
        already = not changed and re.search(r"\balready (?:done|written)\b", say) is not None
        return SkillResult(say + (on_the_screen(b) if changed else ""), ok=changed or already or action == "ask", audit_warning=warning)

    ask = lambda run: lambda m, text: do("ask", lambda b: (run(b, m), False))
    bed = lambda m: int(normalize(m.group("bed").replace("-", " ")))

    def start(m, text):
        from AgentCore.event_log import Damaged
        try:
            busy = [b for b in the_board().view() if b["state"] in ("held", "ready")]
        except Damaged:
            return SkillResult("The discharge board's record was changed outside JARVIS. Put it aside, keep it, and begin a new one? Say yes or no.",
                               confirm=lambda: do("start", lambda b: (b.log.set_aside(), b.start())[1]))
        if busy:
            return SkillResult(f"A discharge board is open with {len(busy)} patient{'s' if len(busy) > 1 else ''} still to leave. Close it and start again? Say yes or no.",
                               confirm=lambda: do("start", lambda b: b.start()))
        return do("start", lambda b: b.start())

    def hospital(run) -> SkillResult:
        """`run(the reader, hospital_facts)`: only from a system marked as a test system."""
        from AgentCore.hospital import fhir_reader, hospital_facts
        try:
            hospital_facts.must_be_a_test_system()
            return run((client_factory or fhir_reader.ReadOnlyFHIRClient)(), hospital_facts)
        except fhir_reader.NotConfigured:
            return SkillResult("No hospital system is connected on this PC. Say 'start the practice discharge board' for one with invented patients.", ok=False)
        except hospital_facts.NotATestSystem:
            return SkillResult("I only read a hospital's test system for this board, and the one on this PC isn't marked as a test system. With real patients it needs the hospital's written permission first.", ok=False)
        except fhir_reader.RefusedRequest as e:
            return SkillResult(f"I won't read from that hospital system: {e}.", ok=False)
        except ValueError as e:  # the hospital's own file
            return SkillResult(f"The list of what the hospital's entries mean is written wrong ({e}). Nothing has changed.", ok=False)
        except fhir_reader.ReadFailed as e:
            audit_skill("practice_discharge", "read", "fhir", "read stays (read only)", ok=False, error="read_failed")
            return SkillResult(f"I couldn't read the hospital's system: {e}. Nothing has changed.", ok=False)

    def read_all(client, hospital_facts, stays, no=None):
        """What the system says about each stay, and the beds it couldn't be asked about."""
        from AgentCore.hospital.fhir_reader import ReadFailed
        found, failed = {}, []
        for n, stay in stays.items():
            try:
                found[n] = hospital_facts.facts(client, stay, clock(), after=said + discharge_board.CLOCKS if (said := ((no or {}).get(n) or {}).get("medicines")) else 0)
            except ReadFailed as e:
                if not found and not failed and "could not reach" in str(e):
                    raise  # it is down: don't wait for each bed
                failed.append(n)
        for n in found:  # who read which record
            audit_skill("practice_discharge", "read", f"fhir:Encounter/{stays[n]}", "read discharge steps (read only)", ok=True)
        return found, failed

    def missed(failed) -> str:
        return f" I couldn't read bed{'s' if len(failed) > 1 else ''} {discharge_board._and([str(n) for n in failed])}." if failed else ""

    def begin_from_there(client, hospital_facts) -> SkillResult:
        stays, more = hospital_facts.open_stays(client, clock(), discharge_board.MOST_STAYS)
        if not stays:
            return SkillResult("The hospital's system has no open in-patient stay, so there is nothing to put on the board. Nothing has changed.", ok=False)
        found, failed = read_all(client, hospital_facts, dict(enumerate(stays, 1)))
        started = do("start", lambda b: b.start_from(stays))
        if not started.ok:
            return started
        news = do("read", lambda b: b.heard_from_the_system(found))
        return SkillResult(started.text + (" There may be more stays than these." if more else f" I looked at stays of the last {hospital_facts.DAYS} days.") + (f" {news.text}" if news.ok else "") + missed(failed), ok=True, audit_warning=started.audit_warning or news.audit_warning)

    def start_from_there(m, text):
        from AgentCore.event_log import Damaged
        try:
            busy = [b for b in the_board().view() if b["state"] in ("held", "ready")]
        except Damaged:
            return start(m, text)
        if busy:
            return SkillResult(f"A discharge board is open with {len(busy)} patient{'s' if len(busy) > 1 else ''} still to leave. Close it and start again from the test hospital? Say yes or no.",
                               confirm=lambda: hospital(begin_from_there))
        return hospital(begin_from_there)

    def compare(m, text):
        from AgentCore.event_log import Damaged
        try:
            stays, no, is_open = the_board().stays(), the_board().said_no(), bool(the_board().log.events())
        except Damaged:
            return do("ask", lambda b: (b.who_can_leave(), False))  # says so
        if not stays:
            return SkillResult("This board has invented patients, so no hospital system knows them. Say 'start the discharge board from the test hospital' for test patients." if is_open else discharge_board.NO_BOARD, ok=False)

        def run(client, hospital_facts):
            found, failed = read_all(client, hospital_facts, stays, no)
            if not found:
                return SkillResult("I couldn't read any of these stays, so nothing has changed.", ok=False)
            r = do("read", lambda b: b.heard_from_the_system(found))
            nothing_new = r.text.startswith("Nothing new")
            return SkillResult(r.text + missed(failed), ok=r.ok or nothing_new, audit_warning=r.audit_warning)
        return hospital(run)

    def pays(m, text):
        who = next(p for p in _PAYERS if m.groupdict().get(p))
        return do("payer", lambda b: b.payer(bed(m), who))

    def show(m, text):
        from AgentCore.event_log import Damaged
        try:
            b = the_board()
            events, where = b.log.events(), b.log.path.parent
            if not events:
                return SkillResult(discharge_board.NO_BOARD, ok=False)
            screen.write(events, b.view(), where)
        except Damaged:
            return do("ask", lambda b: (b.who_can_leave(), False))  # says so
        except OSError as e:
            return SkillResult(f"I couldn't write the board's page ({type(e).__name__}).", ok=False)
        if not screen.is_open() and not screen.open_window(where):
            return SkillResult("I can't open the board's window on this computer.", ok=False)
        seen = screen.shows(len(events), 15.0)
        return SkillResult("The discharge board is on the screen." if seen else "I opened the discharge board, but I can't see it on the screen.", ok=seen is not False, verified=seen)

    def told(m, text):
        """"the summary for bed 4 is (not) ready", with or without who says so."""
        which, no, by = words[m.group("step").lower()], m.groupdict().get("no"), m.groupdict().get("who")
        role = _role(by) if by else ""
        said = " ".join(m.group("state").lower().split())
        if which == "bill" and said in ("paid", "settled"):
            which = "payment"
        the = next(s for s in steps if s["id"] == which)
        its = the["who"]
        if which != "payment" or said not in ("paid", "settled"):
            if (not no or said in ("paid", "settled")) and said not in the["done"]:  # "not ready" is not given either
                which_word = the["done"][0]
                return SkillResult(f"'{said.capitalize()}' doesn't tell me that {the['name']} {discharge_board._is(the['name'])} {which_word}, so I changed nothing. Say it like '{the['name']} for bed {bed(m)} {discharge_board._is(the['name'])} {'not ' if no else ''}{which_word}'.", ok=False)
        if no:
            return do("not_done", lambda b: b.not_done(bed(m), which, by=role))
        if role and role != its:
            return do("confirm", lambda b: b.confirm(bed(m), which, role))
        return do("done", lambda b: b.done(bed(m), which))

    def confirms(m, text):
        which, role = words[m.group("step").lower()], _role(m.group("who"))
        if role == next(s["who"] for s in steps if s["id"] == which):
            return SkillResult(f"That is the {role}'s own step, so somebody else has to confirm it. I changed nothing.", ok=False)
        return do("confirm", lambda b: b.confirm(bed(m), which, role))

    def left(m, text):
        try:
            still = the_board().open_before_leaving(bed(m))
        except Exception:
            still = []  # `do` says what is wrong
        if still:
            names = discharge_board._and(still)
            return SkillResult(f"Still open for bed {bed(m)}: {names}. Write down that the patient has left anyway? Say yes or no.",
                               confirm=lambda: do("done", lambda b: b.done(bed(m), "left")))
        return do("done", lambda b: b.done(bed(m), "left"))

    fact = lambda which: lambda m, text: do("done", lambda b: b.done(bed(m), which))
    may_go = lambda m, text: do("done", lambda b: b.done(bed(m), "may_go", doctor_named=bool(re.search(r"\bdoctor\b", text, re.I))))
    says = rf"(?:{_WHO} (?:says?|said)(?: that)? )?"
    state = rf"(?:is|are|was|were|has been|have been) (?:now |all )?(?P<no>not (?:yet )?)?(?:been )?{_DONE}(?: yet| now)?"
    return [
        Skill("board_start", [rf"^(?:start|begin|make|open) (?:a |the )?new {_BOARD}$", rf"^(?:start|begin) (?:a |the )?{_BOARD}$"], start, changes_state=True),
        Skill("board_from_hospital", [rf"^(?:start|begin|open|make|fill) (?:a |the )?(?:new )?{_BOARD} (?:from|with|out of) {_FROM_THERE}$"], start_from_there, changes_state=True),
        Skill("board_compare", [rf"^(?:check|compare|update|refresh) (?:the |my )?{_BOARD}(?: (?:against|with|from|in) {_FROM_THERE})?$", rf"^what does {_FROM_THERE} say about (?:the )?discharges?\??$"], compare, changes_state=True),
        Skill("board_payer", [rf"^{_BED} (?:" + "|".join(f"(?P<{p}>{words})" for p, words in _PAYERS.items()) + r")$"], pays, changes_state=True),
        Skill("board_show", [rf"^(?:show|open|bring up|display)(?: me)?(?: the| my)? {_BOARD}(?: on (?:the )?screen)?$"], show),
        Skill("board_may_go", [rf"^(?:(?:the )?doctor says (?:that )?)?{_BED} (?:can|may) (?:now )?(?:go(?: home)?|leave|be discharged)(?: today| now)?$",
                               rf"^(?:please )?(?:start (?:the )?discharge (?:of|for)|discharge) {_BED}(?: today| now)?$"], may_go, changes_state=True),
        Skill("board_stop", [rf"^(?:(?:the )?doctor says (?:that )?)?{_BED} (?:can't|cannot|can not|may not|must not|should not|shouldn't) (?:go(?: home)?|leave|be discharged)(?: today| now| yet)?$",
                             rf"^(?:please )?(?:stop|cancel|hold) (?:the )?discharge (?:of|for) {_BED}$"], lambda m, text: do("not_done", lambda b: b.not_done(bed(m), "may_go")), changes_state=True),
        Skill("board_told", [rf"^{says}(?:the |its )?{step} (?:for|of) {_BED} {state}$", rf"^{says}{_BED}(?:'s| has (?:its|the|their)) {step} {state}$", rf"^{says}(?:the )?{step} {state} for {_BED}$"], told, changes_state=True),
        Skill("board_confirm", [rf"^{_WHO} (?:confirms?|confirmed) (?:the )?{step} (?:for|of) {_BED}$"], confirms, changes_state=True),
        Skill("board_paid", [rf"^{_BED} (?:has |have )?(?:paid|settled)(?: the bill)?$"], fact("payment"), changes_state=True),
        Skill("board_approved", [rf"^(?:the )?(?:insurer|insurance|t\.?p\.?a\.?)(?: has)? approved {_BED}$"], fact("insurer"), changes_state=True),
        Skill("board_asked", [rf"^(?:we |i )?(?:have |has )?asked (?:the )?(?:insurer|insurance|t\.?p\.?a\.?) (?:for|about) {_BED}$", rf"^(?:the )?(?:insurer|insurance|t\.?p\.?a\.?) (?:is|was|has been) asked (?:for|about) {_BED}$"],
              lambda m, text: do("asked", lambda b: b.asked(bed(m))), changes_state=True),
        Skill("board_left", [rf"^{_BED} (?:has |is )?(?:left|gone(?: home)?|discharged)(?: now)?$"], left, changes_state=True),
        Skill("board_still_here", [rf"^{_BED} (?:has not|hasn't|did not|didn't) (?:left|leave|gone(?: home)?)(?: yet)?$", rf"^{_BED} is (?:still here|not gone|back)(?: yet| again)?$"], lambda m, text: do("not_done", lambda b: b.not_done(bed(m), "left")), changes_state=True),
        Skill("board_clean", [rf"^bed (?:number )?(?P<bed>{_NUMBER}) (?:is|has been) (?:now )?(?:clean|cleaned)(?: now)?$"], fact("clean"), changes_state=True),
        Skill("board_held", [rf"^(?:what|who)(?:'s| is) (?:holding|blocking|delaying|keeping)(?: up| back)? (?:the discharge of )?{_BED}(?:'s discharge)?(?: up| back)?\??$",
                             rf"^what(?:'s| is) (?:still )?(?:left|missing|pending|open) (?:for|on|with) {_BED}\??$", rf"^what does {_BED} (?:still )?need\??$",
                             rf"^why is {_BED} (?:still (?:here|waiting)|waiting|not gone(?: home)?)(?: yet)?\??$", rf"^why has(?:n't| not) {_BED} (?:left|gone(?: home)?)(?: yet)?\??$"],
              ask(lambda b, m: b.held(bed(m)))),
        # Not "the history of bed 4": to a doctor that is the medical history.
        Skill("board_story", [rf"^what(?:'s| has| is)? happened (?:so far )?with {_BED}(?: so far| today)?\??$",
                              rf"^what(?:'s| has| is)? happened (?:so far )?with the discharge (?:of|for) {_BED}(?: so far| today)?\??$",
                              rf"^(?:tell me |show me |show |give me |what is |what's )?(?:the )?(?:discharge (?:history|timeline|time line)|timeline|time line) (?:of|for) {_BED}\??$",
                              rf"^(?:tell me |show me |show |give me )?{_BED}'s (?:discharge (?:history|timeline|time line)|timeline|time line)$"], ask(lambda b, m: b.story(bed(m)))),
        Skill("board_role", [rf"^what(?:'s| is) (?:still )?(?:waiting|pending|open|left) (?:for|with|on) {_WHO}\??$"], ask(lambda b, m: b.waiting_for(_role(m.group("who"))))),
        Skill("board_can_leave", [r"^who (?:can|could|may) (?:leave|go home)(?: now| today)?\??$", r"^who(?:'s| is) (?:ready to (?:leave|go home)|going home)(?: now| today)?\??$"], ask(lambda b, m: b.who_can_leave())),
        Skill("board_longest", [r"^(?:what|which (?:discharge|step|bed)) (?:has been|has|is) wait(?:ed|ing) (?:the )?longest\??$"], ask(lambda b, m: b.longest())),
        Skill("board_late", [r"^(?:what|which) discharges? (?:is|are) (?:late|delayed)\??$", r"^(?:what|which) discharge steps? (?:is|are) late\??$"], ask(lambda b, m: b.longest(only_late=True))),
        Skill("board_numbers", [r"^how long (?:do|did|are|does) (?:the |our |a )?discharges? tak(?:e|ing)(?: today| now)?\??$", r"^(?:show|tell me|what are) (?:me )?(?:the )?discharge (?:numbers|times)\??$"], ask(lambda b, m: b.numbers())),
        Skill("board_undo", [r"^undo (?:the )?(?:last )?discharge (?:change|step)$"], lambda m, text: do("undo", lambda b: b.undo()), changes_state=True),
    ]
