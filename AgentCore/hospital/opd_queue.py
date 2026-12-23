"""A practice OPD list with invented patients (blueprint, Stage 0.5: "dummy OPD
UI first... cheapest place to make mistakes").

It lives only inside JARVIS and can be undone, so no step needs a yes (trust tier
T0). The day a list like this writes to hospital software, the same words become
clinical writes that must each be confirmed (tier T3): that is a different piece
of work, behind its own gate.

There is no way to give it a patient's name: the patients come from the list
below. JARVIS says token numbers aloud, never names, as it would in a real OPD.
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from AgentCore.event_log import EventLog

WAITING, WITH_DOCTOR, AWAY, TESTS, DONE, BOOKED = "waiting", "with_doctor", "away", "tests", "done", "booked"
#: From where a patient may go where. BOOKED: for a time later today; from that time on
#: the patient counts as waiting, before those who have no time.
MOVES = {WAITING: {WITH_DOCTOR, AWAY, TESTS, BOOKED}, WITH_DOCTOR: {DONE, AWAY, TESTS, BOOKED}, AWAY: {WAITING, WITH_DOCTOR, BOOKED},
         TESTS: {WAITING, WITH_DOCTOR, AWAY, BOOKED}, DONE: {WITH_DOCTOR}, BOOKED: {WAITING, WITH_DOCTOR, AWAY, TESTS}}
SAID = {WAITING: "waiting", WITH_DOCTOR: "with you", AWAY: "marked not here", TESTS: "at tests", DONE: "done", BOOKED: "booked for later"}
_INVENTED = [("Asha", 34, "F"), ("Bimal", 61, "M"), ("Chhaya", 47, "F"), ("Dipak", 25, "M"), ("Ela", 8, "F"), ("Farid", 52, "M"),
             ("Gita", 70, "F"), ("Haren", 39, "M"), ("Indu", 29, "F"), ("Jahar", 66, "M")]
NO_LIST = "No patient list is open. Say 'start the practice queue' to try it with invented patients."


def clock_time(at: str) -> str:
    """"2026-12-23T15:00" is "3 PM"."""
    t = datetime.fromisoformat(at)
    return "12 noon" if (t.hour, t.minute) == (12, 0) else t.strftime("%I:%M %p").lstrip("0").replace(":00 ", " ")


def folder() -> Path:
    return Path(os.environ.get("JARVIS_PRACTICE_OPD_DIR") or Path(__file__).resolve().parents[2] / "state" / "practice_opd")


class OpdQueue:
    def __init__(self, log: Optional[EventLog] = None, clock: Callable[[], datetime] = datetime.now):
        self.log, self._clock = log or EventLog(folder() / "events.jsonl"), clock

    # -- what the list looks like now ------------------------------------
    @staticmethod
    def _standing(events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """The events that count: since the list was opened, without those undone."""
        out: List[Dict[str, Any]] = []
        for e in events:
            if e["what"] == "opened":
                out = [e]
            elif e["what"] == "undone":
                out.pop()
            else:
                out.append(e)
        return out

    @classmethod
    def _list(cls, events: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
        people: Dict[int, Dict[str, Any]] = {}
        for e in cls._standing(events):
            if e["what"] == "opened":
                people = {p["token"]: {**p, "state": WAITING, "since": e["ts"], "came": e["ts"], "notes": [], "at": None} for p in e["patients"]}
            for token, before, after in e.get("moves", ()):
                people[token].update(state=after, since=e["ts"], at=None)
            if e["what"] == "booked":
                people[e["token"]]["at"] = e["at"]
            if e["what"] == "noted":
                people[e["token"]]["notes"].append(e["note"])
        return people

    def patients(self) -> List[Dict[str, Any]]:
        return list(self._list(self.log.events()).values())

    # -- changes: each is one event ---------------------------------------
    def _change(self, why: str, decide) -> Tuple[str, bool]:
        """`decide(people)` returns (event or None, what to say)."""
        def at_once(events):
            people = self._list(events)
            if not people and why != "start":
                return None, (NO_LIST, False)
            event, say = decide(people, events) if why in ("undo", "start") else decide(people)
            for token, before, after in (event or {}).get("moves", ()):
                assert people[token]["state"] == before and after in MOVES[before]
            return ({"list": "practice_opd", "why": why, **event} if event else None), (say, event is not None)
        return self.log.change(at_once)

    def start(self, how_many: int = 8) -> Tuple[str, bool]:
        people = [{"token": n, "name": name, "age": age, "sex": sex} for n, (name, age, sex) in enumerate(_INVENTED[:how_many], 1)]
        return self._change("start", lambda now, _: ({"what": "opened", "patients": people},
                            f"The practice list is open: {len(people)} invented patients are waiting. Say 'next patient' to begin."))

    @staticmethod
    def _with_doctor(people) -> Optional[int]:
        return next((t for t, p in people.items() if p["state"] == WITH_DOCTOR), None)

    def _due(self, p) -> bool:
        return p["state"] == BOOKED and p["at"] <= self._clock().isoformat(timespec="minutes")

    def _waiting(self, people) -> List[int]:
        """Whose time has come, by time; then those without a time, by token."""
        due = sorted((p["at"], t) for t, p in people.items() if self._due(p))
        return [t for _, t in due] + sorted(t for t, p in people.items() if p["state"] == WAITING)

    def _later(self, people) -> List[int]:
        return [t for _, t in sorted((p["at"], t) for t, p in people.items() if p["state"] == BOOKED and not self._due(p))]

    def _left(self, people) -> str:
        n, later = len(self._waiting(people)), len(self._later(people))
        others = [f"{k} {word}" for k, word in ((sum(p["state"] == s for p in people.values()), w) for s, w in ((AWAY, "not here"), (TESTS, "at tests"))) if k]
        others += [f"{later} booked for later"] if later else []
        return ("Nobody is waiting" if not n else f"{n} waiting") + ("; " + ", ".join(others) if others else "") + "."

    def next(self) -> Tuple[str, bool]:
        def decide(people):
            now, waiting = self._with_doctor(people), self._waiting(people)
            moves = ([[now, WITH_DOCTOR, DONE]] if now else []) + ([[waiting[0], people[waiting[0]]["state"], WITH_DOCTOR]] if waiting else [])
            if not moves:
                return None, "There is no next patient. " + self._left(people) + self._soon(people)
            for t, _, after in moves:
                people[t]["state"] = after
            said = (f"Token {waiting[0]}, please. " if waiting else "") + (f"Token {now} is done. " if now else "")
            return {"what": "moved", "moves": moves}, said + self._left(people) + ("" if waiting else self._soon(people))
        return self._change("next", self._copied(decide))

    def _soon(self, people) -> str:
        later = self._later(people)
        return f" Token {later[0]} is booked for {clock_time(people[later[0]]['at'])}." if later else ""

    @staticmethod
    def _copied(decide):
        return lambda people: decide({t: dict(p) for t, p in people.items()})

    def call(self, token: int) -> Tuple[str, bool]:
        def decide(people):
            now = self._with_doctor(people)
            if token not in people:
                return None, f"There is no token {token}."
            if now == token:
                return None, f"Token {token} is already with you."
            if now:
                return None, f"Token {now} is still with you. Say 'done with this patient' first, then call token {token}."
            early = f" The booking for {clock_time(people[token]['at'])} is taken off." if token in self._later(people) else ""
            return {"what": "moved", "moves": [[token, people[token]["state"], WITH_DOCTOR]]}, f"Token {token}, please.{early}"
        return self._change("call", decide)

    def move(self, why: str, to: str, token: Optional[int], say: str) -> Tuple[str, bool]:
        """`token` None: the patient with the doctor."""
        def decide(people):
            t = self._with_doctor(people) if token is None else token
            if t is None:
                return None, "Nobody is with you now. Say the token number, like 'token 5 is not here'."
            if t not in people:
                return None, f"There is no token {t}."
            before = people[t]["state"]
            if before == to or to not in MOVES[before]:
                return None, f"Token {t} is {'already ' if before == to else ''}{SAID[before]}. I changed nothing."
            gone = f" The booking for {clock_time(people[t]['at'])} is taken off." if before == BOOKED else ""
            return {"what": "moved", "moves": [[t, before, to]]}, say.format(t=t) + gone
        return self._change(why, decide)

    def book(self, token: Optional[int], when: Callable[[Optional[datetime]], Optional[datetime]]) -> Tuple[str, bool]:
        """`when(present booking)` gives the new time, or None if it can't be understood."""
        def decide(people):
            t = self._with_doctor(people) if token is None else token
            if t is None:
                return None, "Nobody is with you now. Say the token number, like 'push token 5 to 3 pm'."
            if t not in people:
                return None, f"There is no token {t}."
            p, now = people[t], self._clock()
            if p["state"] == DONE:
                return None, f"Token {t} is done for today. I changed nothing."
            at = when(datetime.fromisoformat(p["at"]) if p["at"] else None)
            if at is None:
                return None, "I'm not sure of the time, so I changed nothing. Say it with am or pm, like 'push token 5 to 3 pm'."
            if at.date() != now.date() or at <= now:
                return None, "That time isn't later today, and this list is only for today. I changed nothing."
            at_text = at.isoformat(timespec="minutes")
            if at_text == p["at"]:
                return None, f"Token {t} is already booked for {clock_time(at_text)}."
            same = [n for n in self._later(people) if n != t and people[n]["at"] == at_text]
            said = f"Token {t} is booked for {clock_time(at_text)}" + (f" instead of {clock_time(p['at'])}" if p["at"] else "") + "."
            said += f" Token {same[0]} has the same time." if same else ""
            return {"what": "booked", "token": t, "at": at_text, "was": p["at"], "moves": [] if p["state"] == BOOKED else [[t, p["state"], BOOKED]]}, said
        return self._change("book", decide)

    def unbook(self, token: Optional[int]) -> Tuple[str, bool]:
        def decide(people):
            if token is None or token not in people:
                return None, f"There is no token {token}." if token is not None else "Whose appointment? Say it like 'cancel the appointment for token 5'."
            if people[token]["state"] != BOOKED:
                return None, f"Token {token} has no appointment. I changed nothing."
            return {"what": "moved", "moves": [[token, BOOKED, WAITING]]}, f"Token {token} has no time any more, and is waiting."
        return self._change("unbook", decide)

    def note(self, text: str, token: Optional[int]) -> Tuple[str, bool]:
        def decide(people):
            t = self._with_doctor(people) if token is None else token
            if t is None or t not in people:
                return None, f"There is no token {t}." if t is not None else "Nobody is with you now. Say the token number, like 'note for token 5'."
            return {"what": "noted", "token": t, "note": text}, f"Noted for token {t}: {text}"
        return self._change("note", decide)

    def undo(self) -> Tuple[str, bool]:
        def decide(people, events):
            last = self._standing(events)[-1]
            if last["what"] == "opened":
                return None, "There is nothing to undo."
            if last["what"] == "noted":
                return {"what": "undone", "undoes": last["seq"]}, f"Undone: the last note for token {last['token']} is removed from the list."
            if last["what"] == "booked" and not last["moves"]:
                return {"what": "undone", "undoes": last["seq"]}, f"Undone: token {last['token']} is booked for {clock_time(last['was'])} again."
            now = self._list(events[:events.index(last)])  # as it was before that change
            back = ", ".join(f"token {t} is " + (f"booked for {clock_time(now[t]['at'])}" if before == BOOKED else SAID[before]) + " again" for t, before, _ in last["moves"])
            return {"what": "undone", "undoes": last["seq"]}, f"Undone: {back}."
        return self._change("undo", decide)

    # -- questions ---------------------------------------------------------
    def who(self) -> str:
        people = self._list(self.log.events())
        if not people:
            return NO_LIST
        now, waiting = self._with_doctor(people), self._waiting(people)
        return (f"Token {now} is with you. " if now else "Nobody is with you. ") + (f"Token {waiting[0]} is next. " if waiting else "") + self._left(people) + self._soon(people)

    def appointments(self, only_next: bool = False) -> str:
        people = self._list(self.log.events())
        if not people:
            return NO_LIST
        due, later = [t for t in self._waiting(people) if people[t]["state"] == BOOKED], self._later(people)
        if not due and not later:
            return "Nobody on the practice list has an appointment. " + self._left(people)
        late = "".join(f"Token {t} was booked for {clock_time(people[t]['at'])} and is waiting. " for t in due)
        if only_next:
            return (late + (f"The next appointment is token {later[0]} at {clock_time(people[later[0]]['at'])}." if later else "No more after that.")).strip()
        return (late + ("Booked: " + ", ".join(f"token {t} at {clock_time(people[t]['at'])}" for t in later) + "." if later else "")).strip()
