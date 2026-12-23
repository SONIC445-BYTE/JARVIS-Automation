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
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from AgentCore.event_log import EventLog

WAITING, WITH_DOCTOR, AWAY, TESTS, DONE = "waiting", "with_doctor", "away", "tests", "done"
#: From where a patient may go where.
MOVES = {WAITING: {WITH_DOCTOR, AWAY, TESTS}, WITH_DOCTOR: {DONE, AWAY, TESTS}, AWAY: {WAITING, WITH_DOCTOR},
         TESTS: {WAITING, WITH_DOCTOR, AWAY}, DONE: {WITH_DOCTOR}}
SAID = {WAITING: "waiting", WITH_DOCTOR: "with you", AWAY: "marked not here", TESTS: "at tests", DONE: "done"}
_INVENTED = [("Asha", 34, "F"), ("Bimal", 61, "M"), ("Chhaya", 47, "F"), ("Dipak", 25, "M"), ("Ela", 8, "F"), ("Farid", 52, "M"),
             ("Gita", 70, "F"), ("Haren", 39, "M"), ("Indu", 29, "F"), ("Jahar", 66, "M")]
NO_LIST = "No patient list is open. Say 'start the practice queue' to try it with invented patients."


def folder() -> Path:
    return Path(os.environ.get("JARVIS_PRACTICE_OPD_DIR") or Path(__file__).resolve().parents[2] / "state" / "practice_opd")


class OpdQueue:
    def __init__(self, log: Optional[EventLog] = None):
        self.log = log or EventLog(folder() / "events.jsonl")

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
                people = {p["token"]: {**p, "state": WAITING, "since": e["ts"], "came": e["ts"], "notes": []} for p in e["patients"]}
            for token, before, after in e.get("moves", ()):
                people[token].update(state=after, since=e["ts"])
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

    @staticmethod
    def _waiting(people) -> List[int]:
        return sorted(t for t, p in people.items() if p["state"] == WAITING)

    @classmethod
    def _left(cls, people) -> str:
        n = len(cls._waiting(people))
        others = [f"{k} {word}" for k, word in ((sum(p["state"] == s for p in people.values()), w) for s, w in ((AWAY, "not here"), (TESTS, "at tests"))) if k]
        return ("Nobody is waiting" if not n else f"{n} waiting") + ("; " + ", ".join(others) if others else "") + "."

    def next(self) -> Tuple[str, bool]:
        def decide(people):
            now, waiting = self._with_doctor(people), self._waiting(people)
            moves = ([[now, WITH_DOCTOR, DONE]] if now else []) + ([[waiting[0], WAITING, WITH_DOCTOR]] if waiting else [])
            if not moves:
                return None, "There is no next patient. " + self._left(people)
            for t, _, after in moves:
                people[t]["state"] = after
            said = (f"Token {waiting[0]}, please. " if waiting else "") + (f"Token {now} is done. " if now else "")
            return {"what": "moved", "moves": moves}, said + self._left(people)
        return self._change("next", self._copied(decide))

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
            return {"what": "moved", "moves": [[token, people[token]["state"], WITH_DOCTOR]]}, f"Token {token}, please."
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
            return {"what": "moved", "moves": [[t, before, to]]}, say.format(t=t)
        return self._change(why, decide)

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
            back = ", ".join(f"token {t} is {SAID[before]} again" for t, before, _ in last["moves"])
            return {"what": "undone", "undoes": last["seq"]}, f"Undone: {back}."
        return self._change("undo", decide)

    # -- questions ---------------------------------------------------------
    def who(self) -> str:
        people = self._list(self.log.events())
        if not people:
            return NO_LIST
        now, waiting = self._with_doctor(people), self._waiting(people)
        return (f"Token {now} is with you. " if now else "Nobody is with you. ") + (f"Token {waiting[0]} is next. " if waiting else "") + self._left(people)
