"""The practice discharge board: what is still missing before a patient can leave,
who has to do it, and since when (docs/STAGE2_DISCHARGE_DESIGN.md, part 2.1).

Invented patients only, known by bed number; nothing goes to hospital software.
JARVIS writes down what people say. It never decides that a patient may go, never
marks a step by itself and holds no clinical facts: "summary not ready", never
what is in it.

The board is worked out from its events (AgentCore/event_log.py), so every change
has a time and can be undone. A step called done is "said"; one that only the
hospital's system shows is "seen" (part 2.2, a TEST system, read only). It is
"confirmed" when somebody whose step it isn't says so too. The pharmacy's word and the
pharmacy's own entry are ONE source, so they don't confirm each other (blueprint v3.2:
ten "dispensed" entries by one person prove nothing). Here one person reports what the
others say; independent people come with 2.4 (each role at its own PC).

A "no" is stronger than a "yes": when the nurse says the medicines aren't there, the
step is open again, whatever the pharmacy or the hospital's system says. Only an entry
that is clearly newer than the "no" counts against it. And a system that shows nothing
doesn't make a step undone: it is written down late, or never.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from statistics import median
from typing import Any, Callable, Dict, List, Optional, Tuple

from AgentCore.event_log import EventLog

STEPS_FILE = Path(__file__).with_name("discharge_steps.yaml")
WAITS, OPEN, SAID, SEEN, CONFIRMED = "waits", "open", "said", "seen", "confirmed"
SYSTEM = "hospital's system"
NO_BOARD = "No discharge board is open. Say 'start the practice discharge board' to try one with invented patients."
#: Eight invented patients: bed, and who pays.
_INVENTED = ((1, "self"), (2, "insurer"), (3, "scheme"), (4, "insurer"), (5, "self"), (6, "scheme"), (7, "self"), (8, "insurer"))
PAYER = {"self": "pays themselves", "insurer": "insured", "scheme": "government scheme", "unknown": "payer not known"}
MOST_STAYS = 12
#: The hospital's clock and this PC's differ, so an entry must be this much later than a "no" (seconds).
CLOCKS = 120


def folder() -> Path:
    return Path(os.environ.get("JARVIS_DISCHARGE_DIR") or Path.home() / ".jarvis" / "practice_discharge")


def read_steps(path: Path = STEPS_FILE) -> List[Dict[str, Any]]:
    """The steps, checked: a wrong file must stop here, not hide a step on the board."""
    import yaml
    steps, known = [], set()
    for raw in yaml.safe_load(path.read_text(encoding="utf-8")):
        s = {"after": [], "only": None, "minutes": None, "from_asking": False, "words": [], "done": [], **raw}
        late = [a for a in s["after"] if a not in known]
        if late or s["id"] in known or not s["name"] or not s["who"]:
            raise ValueError(f"{path.name}: step '{s['id']}' is written wrong" + (f"; it comes after '{late[0]}', which must stand above it" if late else ""))
        known.add(s["id"])
        steps.append(s)
    if [s["id"] for s in steps][:1] != ["may_go"] or "left" not in known:
        raise ValueError(f"{path.name}: the first step must be 'may_go', and 'left' must be there")
    return steps


def for_how_long(seconds: float) -> str:
    m = max(0, int(seconds // 60))
    h, m = divmod(m, 60)
    parts = [f"{n} {word}{'' if n == 1 else 's'}" for n, word in ((h, "hour"), (m, "minute")) if n]
    return " ".join(parts) or "less than a minute"


def _is(name: str) -> str:
    return "are" if name.endswith(("medicines", "papers")) or name.endswith("s") and not name.endswith("ss") else "is"


def _big(name: str) -> str:
    return name[:1].upper() + name[1:]


def _and(things: List[str]) -> str:
    return ", ".join(things[:-1]) + " and " + things[-1] if len(things) > 1 else "".join(things)


class DischargeBoard:
    def __init__(self, log: Optional[EventLog] = None, clock: Callable[[], datetime] = datetime.now, steps: Optional[List[Dict[str, Any]]] = None):
        self.log, self._clock = log or EventLog(folder() / "events.jsonl"), clock
        self.steps = steps or read_steps()
        self._by_id = {s["id"]: s for s in self.steps}

    # -- the board as it is, worked out from the events --------------------
    @staticmethod
    def _standing(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Since the board was opened, without what was undone."""
        out: List[Dict[str, Any]] = []
        for e in events:
            if e["what"] == "opened":
                out = [e]
            elif e["what"] == "undone":
                out = [x for x in out if x["seq"] != e["undoes"]]
            else:
                out.append(e)
        return out

    def _beds(self, events: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
        beds: Dict[int, Dict[str, Any]] = {}
        for e in self._standing(events):
            if e["what"] == "opened":
                beds = {p["bed"]: {**p, "facts": {}} for p in e["patients"]}
                continue
            if e["what"] == "read":  # everything the hospital's system said at one time
                for f in e["facts"]:
                    beds[f["bed"]]["facts"].setdefault(f["step"], dict(self._NOTHING))["seen"] = {k: f.get(k) for k in ("done", "at", "why", "first")}
                continue
            if e["what"] == "payer":
                beds[e["bed"]]["payer"] = e["payer"]
                continue
            fact = beds[e["bed"]]["facts"].setdefault(e["step"], dict(self._NOTHING))
            if e["what"] == "done":
                fact.update(done=e["at"], by=None, told_by=None)  # the last "no" stays: an older entry never counts again
            elif e["what"] == "confirmed":
                if fact["done"]:
                    fact["by"] = e["by"]
                else:  # only the hospital's system had it: this is the first person who says so
                    fact.update(done=e["at"], told_by=e["by"])
            elif e["what"] == "no":
                fact["no"] = e["at"]
            elif e["what"] == "reopened":
                fact.update(done=None, by=None, asked=None, again=e["at"], no=e["at"])
            elif e["what"] == "asked":
                fact["asked"] = e["at"]
        for b in beds.values():
            self._work_out(b)
        return beds

    _GONE = "the entry was taken back"
    _NOTHING = {"done": None, "by": None, "asked": None, "again": None, "no": None, "seen": None, "told_by": None}

    def _work_out(self, bed: Dict[str, Any]) -> None:
        mine = [s for s in self.steps if not s["only"] or bed["payer"] in s["only"] or bed["payer"] == "unknown"]
        ids, steps = {s["id"] for s in mine}, []
        gone: Optional[float] = None
        settled: Dict[str, Optional[float]] = {}  # when a step and everything before it was done; None: not yet
        for s in mine:
            fact = dict(bed["facts"].get(s["id"]) or self._NOTHING)
            seen = fact["seen"]
            if "left" in s["after"] and fact["done"] and not (gone and fact["done"] >= gone):
                fact.update(done=None, by=None)  # cleaned after an earlier leaving that was taken back
            told = fact["done"]
            in_system = bool(seen and seen["done"] and not (fact["no"] and not (seen["first"] and seen["first"] > fact["no"] + CLOCKS)))
            fact["done"] = (min(told, seen["at"]) if told else seen["at"]) if in_system else told
            gone = fact["done"] if s["id"] == "left" else gone
            # Right back to the start: papers given early don't mean that the patient can leave.
            before = [settled[a] for a in s["after"] if a in ids]
            ready = all(before)
            if s["id"] == "left":  # who is gone is gone, whatever was still open
                before = [t for t in before if t]
            settled[s["id"]] = max([fact["done"], *before]) if fact["done"] and all(before) else None
            # `told_by`: the first word came from somebody whose step it isn't, on top of the entry.
            state = (CONFIRMED if fact["by"] or in_system and told and fact["told_by"] else SAID if told else SEEN) if fact["done"] else OPEN if ready else WAITS
            steps.append({"id": s["id"], "name": s["name"], "who": s["who"], "state": state, "at": fact["done"], "by": fact["by"], "asked": fact["asked"], "told": told, "told_by": fact["told_by"], "in_system": in_system,
                          "there": seen["why"] if seen and not seen["done"] and seen["why"] != self._GONE else "",
                          # said here, and the system shows that something is missing; or the other way round
                          "differs": seen["why"] if seen and (told and not seen["done"] or not told and seen["done"] and not in_system) else "",
                          "since": max([t for t in before if t] + [fact["again"] or 0]) or None if state != WAITS else None,
                          "limit": s["minutes"], "from_asking": s["from_asking"]})
        bed["steps"] = steps
        done = {s["id"] for s in steps if s["at"]}
        until = [s["id"] for s in steps][:[s["id"] for s in steps].index("left")]
        bed["state"] = ("empty" if done >= {"left", "clean"} & ids else "left") if "left" in done else "in" if "may_go" not in done else "ready" if done >= set(until) else "held"

    def view(self) -> List[Dict[str, Any]]:
        return [{k: b[k] for k in ("bed", "payer", "state", "steps")} for b in self._beds(self.log.events()).values()]

    def _open(self, bed: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Its open steps. A bed whose doctor hasn't said "may go" has none."""
        return [] if bed["state"] in ("in", "empty") else [s for s in bed["steps"] if s["state"] == OPEN]

    def _late(self, s: Dict[str, Any]) -> bool:
        start = s["asked"] if s["from_asking"] else s["since"]
        return bool(s["limit"] and start and self._clock().timestamp() - start > s["limit"] * 60)

    def _how_long(self, s: Dict[str, Any], say_late: bool = True) -> str:
        now = self._clock().timestamp()
        if s["from_asking"]:
            how = f"asked {for_how_long(now - s['asked'])} ago" if s["asked"] else f"not asked yet, for {for_how_long(now - s['since'])}"
        else:
            how = f"for {for_how_long(now - s['since'])}"
        return how + (", late" if say_late and self._late(s) else "")

    # -- changes: each is one event ----------------------------------------
    def _change(self, why: str, bed: Optional[int], decide) -> Tuple[str, bool]:
        """`decide(the bed)` returns (event or None, what to say)."""
        def at_once(events):
            beds = self._beds(events)
            if not beds:
                return None, (NO_BOARD, False)
            if bed not in beds:
                return None, (f"There is no bed {bed} on the board.", False)
            event, say = decide(beds[bed])
            if event is None:
                return None, (say, False)
            event = {"list": "practice_discharge", "why": why, "bed": bed, "at": round(self._clock().timestamp(), 3), **event}
            after = self._beds(events + [{**event, "seq": len(events)}])[bed]
            return event, (f"{say}{self._next(beds[bed], after)}", True)
        return self.log.change(at_once)

    @staticmethod
    def _next(before: Dict[str, Any], after: Dict[str, Any]) -> str:
        """Who can start now because of this change."""
        was = {s["id"] for s in before["steps"] if s["state"] == OPEN} if before["state"] != "in" else set()
        new = [f"{s['who']}, {s['name']}" for s in after["steps"] if s["state"] == OPEN and s["id"] not in was | {"may_go"}] if after["state"] != "in" else []
        return f" Next: {_and(new)}." if new else ""

    def start(self) -> Tuple[str, bool]:
        beds = [{"bed": n, "payer": payer} for n, payer in _INVENTED]
        return self.log.change(lambda events: ({"list": "practice_discharge", "why": "start", "what": "opened", "patients": beds},
                               (f"The practice discharge board is open: {len(beds)} beds with invented patients. Say 'bed 4 can go home' to begin.", True)))

    def start_from(self, stays: List[str]) -> Tuple[str, bool]:
        """A board with the open stays of a hospital's test system. Only the stays' IDs are kept."""
        beds = [{"bed": n, "payer": "unknown", "stay": stay} for n, stay in enumerate(stays, 1)]
        return self.log.change(lambda events: ({"list": "practice_discharge", "why": "start", "what": "opened", "patients": beds},
                               (f"The practice discharge board is open with {len(beds)} stay{'s' if len(beds) != 1 else ''} from the test hospital. Its system doesn't say who lies in which bed, so I numbered them.", True)))

    def _from_there(self, bed: Dict[str, Any]) -> bool:
        return bool(bed.get("stay"))

    def said_no(self) -> Dict[int, Dict[str, float]]:
        """Bed -> step -> the last "no" said here: only what is newer counts against it."""
        return {n: {step: f["no"] for step, f in b["facts"].items() if f["no"]} for n, b in self._beds(self.log.events()).items()}

    def stays(self) -> Dict[int, str]:
        """Bed -> the ID of its stay in the hospital's system, where it came from there."""
        return {n: b["stay"] for n, b in self._beds(self.log.events()).items() if b.get("stay")}

    def heard_from_the_system(self, facts: Dict[int, List[Any]]) -> Tuple[str, bool]:
        """`facts`: bed -> what hospital_facts.facts() found. One event for one reading."""
        def at_once(events):
            before, new, read_at = self._beds(events), [], round(self._clock().timestamp(), 3)
            if not before:
                return None, (NO_BOARD, False)
            for bed, seen in facts.items():
                if bed not in before:
                    continue
                told = {f.step: f for f in seen if f.step in self._by_id}
                for step in self._by_id:
                    f, known = told.get(step), (before[bed]["facts"].get(step) or {}).get("seen")
                    if f and f.done is None:
                        continue  # no answer this time: what was known stays
                    now = {"done": f.done, "at": round(f.at, 3) if f.at else None, "why": f.why, "first": round(f.first, 3) if f.first else None} if f else None
                    if now and f.done and not f.at:  # no time there: since it was first seen
                        now["at"] = known["at"] if known and known["done"] else read_at
                    if now is None and known and known["done"]:
                        now = {"done": False, "at": None, "why": self._GONE, "first": None}  # an entry that was taken back
                    if now and now != known:
                        new.append({"bed": bed, "step": step, **now})
            if not new:
                return None, ("Nothing new in the hospital's system.", False)
            event = {"list": "practice_discharge", "why": "read", "what": "read", "at": read_at, "facts": new}
            after = self._beds(events + [{**event, "seq": len(events)}])
            return event, (self._news(before, after, new), True)
        return self.log.change(at_once)

    def _news(self, before: Dict[int, Any], after: Dict[int, Any], new: List[Dict[str, Any]]) -> str:
        say, differ = [], []
        for f in new:
            was, s = self._step(before[f["bed"]], f["step"]), self._step(after[f["bed"]], f["step"])
            if s is None:
                continue
            name = s["name"]
            if s["differs"] and not s["told"] and f["step"] in ("may_go", "left"):
                differ.append(f"bed {f['bed']} " + ("isn't to go home, but there is a discharge entry" if f["step"] == "may_go" else "is still here, but its stay was closed"))
            elif s["differs"]:
                differ.append(f"{name} for bed {f['bed']}: called done here, but there {f['why']}" if s["told"] else f"{name} for bed {f['bed']}: open here, but there it is done")
            elif was["at"] and not s["at"]:
                say.append(f"{name} for bed {f['bed']} {_is(name)} open again, the entry is gone")
            elif s["in_system"]:
                what = {"may_go": f"bed {f['bed']} may go home", "left": f"bed {f['bed']} has left"}.get(f["step"], f"{name} for bed {f['bed']}, done")
                still = [x["name"] for x in after[f["bed"]]["steps"] if not x["at"] and x["id"] != "clean"] if f["step"] == "left" else []
                say.append(f"{what}, since {self._clock_time(s['at'])}" + (f", with {_and(still)} still open" if still else ""))
            elif s["there"]:
                say.append(f"{name} for bed {f['bed']}, {s['there']}")
        parts = []
        if say:
            parts.append("From the hospital's system: " + "; ".join(say[:5]) + "." + (f" And {len(say) - 5} more, on the board." if len(say) > 5 else ""))
        if differ:
            parts.append("Not the same: " + "; ".join(differ[:3]) + ".")
        return " ".join(parts) or "The hospital's system says nothing new about the steps."

    def payer(self, bed: int, payer: str) -> Tuple[str, bool]:
        def decide(b):
            if b["payer"] == payer:
                return None, f"That is already written down for bed {bed}: {PAYER[payer]}."
            return {"what": "payer", "payer": payer, "was": b["payer"]}, f"Written down for bed {bed}: {PAYER[payer]}."
        return self._change("payer", bed, decide)

    def _step(self, bed: Dict[str, Any], step: str) -> Optional[Dict[str, Any]]:
        return next((s for s in bed["steps"] if s["id"] == step), None)

    def done(self, bed: int, step: str, doctor_named: bool = True) -> Tuple[str, bool]:
        """`doctor_named`: for "may go", whether the sentence said that a doctor decided it."""
        name = self._by_id[step]["name"]

        def decide(b):
            s = self._step(b, step)
            if s is None:
                return None, f"The patient in bed {bed} {PAYER[b['payer']]}, so {name} {_is(name)} not needed. I changed nothing." if b["payer"] == "self" else f"Bed {bed} doesn't need {name}. I changed nothing."
            if s["told"]:
                return None, f"{_big(name)} for bed {bed}: already done at {self._clock_time(s['told'])}."
            if s["at"]:  # only the hospital's system had it: now two sources agree
                return {"what": "done", "step": step, "doctor_named": doctor_named}, f"Written down. The hospital's system has that too, since {self._clock_time(s['at'])}."
            if step == "may_go":
                said = f"Written down: the doctor says bed {bed} can go home." if doctor_named else f"Written down as the doctor's decision: bed {bed} can go home. If it isn't, say 'undo the last discharge change'."
                return {"what": "done", "step": step, "doctor_named": doctor_named}, said
            if "left" in self._by_id[step]["after"] and not self._step(b, "left")["at"]:
                return None, f"The patient in bed {bed} hasn't left yet, so I didn't write down that {name.removeprefix('cleaning ')} is clean." if step == "clean" else f"The patient in bed {bed} hasn't left yet. I changed nothing."
            first = [x["name"] for x in b["steps"] if x["id"] in self._by_id[step]["after"] and not x["at"]]
            said = {"left": f"Bed {bed} has left.", "clean": f"Bed {bed} is clean."}.get(step, f"Written down: {name} for bed {bed}, done.")
            return {"what": "done", "step": step}, said + (f" The hospital's system shows {s['there']}." if s["there"] else "") + (f" Still open before it: {_and(first)}." if first else "")
        return self._change("done", bed, decide)

    def open_before_leaving(self, bed: int) -> List[str]:
        b = self._beds(self.log.events()).get(bed)
        return [s["name"] for s in b["steps"][:[s["id"] for s in b["steps"]].index("left")] if not s["at"]] if b and not self._step(b, "left")["at"] else []

    def not_done(self, bed: int, step: str, by: str = "") -> Tuple[str, bool]:
        name = self._by_id[step]["name"]

        def decide(b):
            s = self._step(b, step)
            if s and not s["at"] and self._from_there(b):
                # There may be an older entry that wasn't read yet. It must not win later.
                return {"what": "no", "step": step, "by": by or None}, f"Written down: bed {bed} isn't to go home." if step == "may_go" else f"Written down: bed {bed} is still here." if step == "left" else f"Written down: {name} for bed {bed}, not done."
            if s is None or not s["at"]:
                return None, f"The doctor hasn't said that bed {bed} can go home, so there is nothing to stop." if step == "may_go" else f"{_big(name)} for bed {bed} {_is(name)} not marked as done. I changed nothing."
            event = {"what": "reopened", "step": step, "by": by or None}
            if s["in_system"]:
                then = f"The discharge of bed {bed} is stopped here" if step == "may_go" else f"Written down: bed {bed} is still here" if step == "left" else f"{_big(name)} for bed {bed} {_is(name)} open again here"
                return event, f"{then}. The hospital's system still has it as done since {self._clock_time(s['at'])}, so please have that checked."
            if step == "may_go":
                return event, f"The discharge of bed {bed} is stopped. What was done stays written down."
            if step == "left":
                return event, f"Written down: bed {bed} is still here."
            if by and by != s["who"]:
                return event, f"It was called done at {self._clock_time(s['at'])}, but the {by} says no. {_big(name)} for bed {bed} {_is(name)} open again."
            return event, f"{_big(name)} for bed {bed} {_is(name)} open again."
        return self._change("not_done", bed, decide)

    def confirm(self, bed: int, step: str, by: str) -> Tuple[str, bool]:
        name = self._by_id[step]["name"]

        def decide(b):
            s = self._step(b, step)
            if s is None or not s["at"]:
                return None, f"{_big(name)} for bed {bed} {_is(name)} not marked as done yet, so there is nothing to confirm."
            if s["by"] or s["told"] and s["told_by"] == by:  # one person's word never counts twice
                return None, f"It is already written down that the {s['by'] or by} confirms that."
            return {"what": "confirmed", "step": step, "by": by}, f"{_big(name)} for bed {bed}: written down that the {by} confirms it."
        return self._change("confirm", bed, decide)

    def asked(self, bed: int) -> Tuple[str, bool]:
        def decide(b):
            s = next((x for x in b["steps"] if x["from_asking"]), None)
            if s is None:
                return None, f"The patient in bed {bed} {PAYER[b['payer']]}, so there is no insurer to ask. I changed nothing."
            if s["at"] or s["asked"]:
                return None, f"{_big(s['name'])} for bed {bed}: already " + (f"done at {self._clock_time(s['at'])}." if s["at"] else f"asked for at {self._clock_time(s['asked'])}.")
            limit = f" They have {for_how_long(s['limit'] * 60)}." if s["limit"] else ""
            return {"what": "asked", "step": s["id"]}, f"Written down: the insurer was asked for bed {bed}.{limit}"
        return self._change("asked", bed, decide)

    def undo(self) -> Tuple[str, bool]:
        def at_once(events):
            standing = [e for e in self._standing(events) if e["what"] != "read"]  # what was read isn't a person's change
            if not standing:
                return None, (NO_BOARD, False)
            last = standing[-1]
            if last["what"] == "opened":
                return None, ("There is nothing to undo.", False)
            if last["what"] == "payer":
                return {"list": "practice_discharge", "why": "undo", "what": "undone", "undoes": last["seq"]}, (f"Undone. Bed {last['bed']}: {PAYER[last['was']]}.", True)
            what = {"done": "not done any more", "confirmed": "no longer confirmed", "reopened": "done again", "no": "I no longer count that as a no", "asked": "not asked yet"}[last["what"]]
            return {"list": "practice_discharge", "why": "undo", "what": "undone", "undoes": last["seq"]}, (f"Undone. {_big(self._by_id[last['step']]['name'])} for bed {last['bed']}: {what}.", True)
        return self.log.change(at_once)

    # -- questions ----------------------------------------------------------
    def _clock_time(self, stamp: float) -> str:
        from AgentCore.hospital.opd_queue import clock_time
        then = datetime.fromtimestamp(stamp)
        days = (self._clock().date() - then.date()).days
        return clock_time(then.isoformat(timespec="minutes")) + ("" if days == 0 else " yesterday" if days == 1 else f" on {then.day} {then:%B}")

    def held(self, bed: int) -> str:
        beds = self._beds(self.log.events())
        if not beds:
            return NO_BOARD
        if bed not in beds:
            return f"There is no bed {bed} on the board."
        b = beds[bed]
        if b["state"] == "in":
            ready = [s["name"] for s in b["steps"] if s["at"]]
            return ("The hospital's system has a discharge entry" + f" for bed {bed}, but the discharge was stopped here." if self._step(b, "may_go")["differs"] else f"The doctor hasn't said that bed {bed} can go home.") + (f" Ready already: {_and(ready)}." if ready else "")
        if b["state"] == "empty":
            return f"Bed {bed} is empty and clean."
        now = self._open(b)
        after = sum(s["state"] == WAITS and s["id"] != "clean" for s in b["steps"])
        if b["state"] == "ready":
            return f"Nothing is holding bed {bed}. Every step before leaving is done."
        text = f"Bed {bed} has left. Still open: " if b["state"] == "left" else f"Bed {bed} is waiting for "
        differs = [f"{s['name']} ({s['differs']})" for s in b["steps"] if s["told"] and s["differs"]]
        return (text + _and([f"{s['name']} ({s['who']}, {self._how_long(s)}{', ' + s['there'] if s['there'] else ', though the hospital has it as done' if s['differs'] else ''})" for s in now]) + "." + (f" {after} more step{'s' if after > 1 else ''} come{'' if after > 1 else 's'} after that." if after else "")
                + (f" Called done, but not in the hospital's system: {_and(differs)}." if differs else "")
                + (f" I don't know who pays. Say 'bed {bed} is insured' or 'bed {bed} pays cash'." if b["payer"] == "unknown" and any(s["who"] == "insurance desk" for s in now) else ""))

    def _said(self, e: Dict[str, Any], payer: str) -> str:
        """One event in words: what was told here, by whom if known."""
        if e["what"] == "payer":
            return "written down that " + {"self": "the patient pays without an insurer", "insurer": "the patient is insured", "scheme": "a government scheme pays"}.get(e["payer"], "nobody knows who pays")
        name, by = self._by_id[e["step"]]["name"], e.get("by")
        was = "were" if _is(name) == "are" else "was"
        if e["what"] == "done":
            return {"may_go": "the doctor said that the patient can go home" if e.get("doctor_named") else "the patient was called ready to go home, no doctor named",
                    "left": "it was written down that the patient left", "clean": "the bed was called clean"}.get(e["step"], f"{name} {was} called done")
        if e["what"] == "asked":
            return "it was written down that the insurer was asked"
        if e["what"] == "confirmed":
            return f"the {by} confirmed {name}"
        what = {"may_go": "the patient isn't to go home", "left": "the patient is still here"}.get(e["step"], f"{name} {_is(name)} not done")
        return f"the {by} said that {what}" if by else f"somebody said that {what}"

    def story(self, bed: int, most: int = 8) -> str:
        """What happened with a bed, in the order of time. What the hospital's system says
        stands where it happened, and is named as such: it is another source."""
        standing = self._standing(self.log.events())
        if not standing:
            return NO_BOARD
        mine = next((p for p in standing[0]["patients"] if p["bed"] == bed), None)
        if mine is None:
            return f"There is no bed {bed} on the board."
        told: List[Tuple[float, str]] = []
        there: Dict[str, Tuple[float, str]] = {}  # the hospital's entry for each step, as it stands
        present = self._clock().timestamp()
        for e in standing[1:]:
            if e["what"] == "read":
                for f in e["facts"]:
                    name = self._by_id[f["step"]]["name"] if f["step"] in self._by_id else ""
                    if f["bed"] == bed and name and not f["done"] and f["step"] in there:  # it was done there, and isn't any more
                        at, words = there.pop(f["step"])
                        told.remove((at, words))
                        was = (at, words.replace("there is a", "there was a").replace(" is entered", " was entered").replace(" are entered", " were entered"))
                        if at <= e["at"] and was not in told:  # never a time that didn't come, and nothing twice
                            told.append(was)
                        told.append((e["at"], f"the entry for {name} was gone from the hospital's system" if f["why"] == self._GONE else
                                     f"the hospital's system no longer had {name} as done" + (f", {f['why']}" if f["why"] else "")))
                    elif f["bed"] == bed and name and f["done"]:
                        if f["step"] in there:
                            told.remove(there[f["step"]])  # the same entry with another time: only as it is now
                        later = " for that time, which is still to come," if f["at"] > present + CLOCKS else ""
                        there[f["step"]] = (f["at"], {"may_go": f"there is a discharge entry{later}", "left": f"the end of the stay is entered{later}"}.get(f["step"], f"{name} {_is(name)} entered as done{later}") + " in the hospital's system")
                        told.append(there[f["step"]])
            elif e["bed"] == bed:
                told.append((e["at"], self._said(e, mine["payer"])))
        now = self.held(bed)
        if not told:
            return f"Nothing is written down for the discharge of bed {bed} yet. {now}"
        told.sort(key=lambda x: x[0])
        lines, last = [], ""
        for at, words in told[-most:]:
            clock = self._clock_time(at)
            lines.append(words if clock == last else f"at {clock} {words}")
            last = clock
        return f"The discharge of bed {bed}{f', the last {most} of {len(told)} entries' if len(told) > most else ''}: {'; '.join(lines)}. Now: {now[0].lower() + now[1:] if now.startswith(('Nothing', 'The ')) else now}"

    def _all_open(self) -> List[Tuple[Dict[str, Any], Dict[str, Any]]]:
        """(bed, step), the one open longest first."""
        beds = self._beds(self.log.events())
        return sorted(((b, s) for b in beds.values() for s in self._open(b)), key=lambda x: (x[1]["since"], x[0]["bed"]))

    def waiting_for(self, who: str) -> str:
        if not self.log.events():
            return NO_BOARD
        rows = [f"bed {b['bed']}, {s['name']}, {self._how_long(s)}" for b, s in self._all_open() if s["who"] == who]
        return f"Waiting for the {who}: " + "; ".join(rows) + "." if rows else f"Nothing is waiting for the {who}."

    def longest(self, only_late: bool = False) -> str:
        if not self.log.events():
            return NO_BOARD
        rows = [f"bed {b['bed']}, {s['name']} ({s['who']}, {self._how_long(s, not only_late)})" for b, s in self._all_open() if not only_late or self._late(s)]
        if not rows:
            return "Nothing is late." if only_late else "No discharge step is open."
        more = f" And {len(rows) - 3} more." if len(rows) > 3 else ""
        return ("Late: " if only_late else "Waiting longest: ") + "; ".join(rows[:3]) + "." + more

    def who_can_leave(self) -> str:
        beds = self._beds(self.log.events())
        if not beds:
            return NO_BOARD
        ready, held = ([b["bed"] for b in beds.values() if b["state"] == s] for s in ("ready", "held"))
        names = lambda ns: ("bed " if len(ns) == 1 else "beds ") + _and([str(n) for n in ns])
        return (f"Ready to leave: {names(ready)}." if ready else "Nobody is ready to leave.") + (f" Still waiting for something: {names(held)}." if held else "")

    def numbers(self) -> str:
        beds = self._beds(self.log.events())
        if not beds:
            return NO_BOARD
        took = [self._step(b, "left")["at"] - self._step(b, "may_go")["at"] for b in beds.values() if b["state"] in ("left", "empty") and self._step(b, "may_go")["at"]]
        if not took:
            return "Nobody on the board has left yet, so there is nothing to count."
        spent: Dict[str, List[float]] = {}
        for b in beds.values():
            for s in b["steps"]:
                if s["at"] and s["since"] and s["id"] not in ("may_go", "clean"):
                    spent.setdefault(s["name"], []).append(max(0, s["at"] - s["since"]))
        name = max(spent, key=lambda n: median(spent[n])) if spent else ""
        n = len(took)
        return (f"{n} patient{'s have' if n > 1 else ' has'} left. From the doctor's word to leaving took {for_how_long(median(took))}" + (" in the middle case." if n > 1 else ".")
                + (f" The slowest step was {name}, {for_how_long(median(spent[name]))}." if name else ""))
