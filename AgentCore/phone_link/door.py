"""What the paired phone may see and do. Its owner's choice (29 Dec 2026): see what JARVIS
is doing and stop it, answer its yes/no questions, give safe orders, be told when a job is
done, and take control where only a person may act (control.py).

  goes to the phone   working, asking, done; the steps of a job; what the phone itself ordered
  stays on the PC     whatever is about a patient (stays_here), and every other answer:
                      the phone only learns that JARVIS is speaking
  never from a phone  what gate.py refuses: typing, sending, deleting, records, files, code
  a yes from a phone  only where may_answer() says so; other questions wait at the PC
"""
from __future__ import annotations

import secrets
import threading
import time
from typing import Callable, Dict, Optional

from AgentCore import halt, stays_here
from AgentCore.agent_loop import CLOSE, LOCAL_WRITE, NAVIGATE, OPEN, READ_ONLY
from AgentCore.remote.gate import HELP, Gate

_MAY_ANSWER = {OPEN, NAVIGATE, READ_ONLY, CLOSE}
MAY_ANSWER_SKILLS = {"reminders", "alarm", "volume_set", "volume_step", "mute", "close_app", "play", "weather"}
KEPT = "This is about a patient, so it stays on the PC."
AT_THE_PC = "JARVIS has a question that needs an answer at the PC."
ANSWER_WITHIN = 60.0  # seconds; at the PC alone it is 8
MOODS = {"sleep": "sleep", "wake": "listen", "listen": "listen", "think": "think", "speak": "speak", "execution": "work"}


def may_answer(step) -> bool:
    """May the phone say yes to this step of a job? The kind isn't enough for a skill: pressing a
    button in a ward program and forgetting everything are of the same kind as the volume."""
    if step.tool.startswith("skill:"):
        return step.tool.removeprefix("skill:") in MAY_ANSWER_SKILLS
    return step.action_class in _MAY_ANSWER


def may_show(step) -> bool:
    """May the phone see the words of this step? Of any other it sees only the number."""
    return may_answer(step) or step.action_class == LOCAL_WRITE and not step.tool.startswith("skill:")


def words(text: str) -> str:
    """Text for the phone's screen, or the sentence that says why not."""
    text = " ".join((text or "").split())
    return KEPT if text and stays_here.why_not(text, stays_here.SAID) else text[:300]


class Door:
    def __init__(self, send: Callable[[Dict], bool], router, run_action: Callable, run_skill: Callable,
                 record: Callable[[str, str, bool], None] = lambda what, why, ok: None, stop: Callable[[], None] = lambda: halt.tell("the phone"),
                 forget: Callable[[], None] = lambda: None, control=None, now=time.time):
        self._send, self._record, self._stop, self._forget, self._control = send, record, stop, forget, control
        self._gate = Gate(None, router, run_action, run_skill, record=record, now=now)
        self._lock, self._busy = threading.Lock(), threading.Lock()
        self._ask: Optional[Dict] = None      # what the phone sees
        self._reply: Optional[str] = None     # "yes" or "no", for the conversation at the PC
        self._from_order = False              # the question came from an order of the phone itself
        self._mood, self._text, self._job = "sleep", "", ""

    # ------------------------------------------------------------ PC -> phone
    def state(self, name: str) -> None:
        self._show(MOODS.get(name, "sleep"), self._job)

    def step(self, at: int, of: int, text: str) -> None:
        """A job begins its next step."""
        self._job = words(f"{at}/{of}: {text}" if text else f"{at}/{of}")
        self._show("work", self._job)

    def _show(self, mood: str, text: str) -> None:
        if (mood, text) != (self._mood, self._text):
            self._mood, self._text = mood, text
            self._send({"state": {"mood": mood, "text": text}})

    def look(self) -> None:
        self._send({"state": {"mood": self._mood, "text": self._text}})
        self._send({"ask": self._ask})

    def done(self, text: str, ok: bool) -> None:
        self._job = ""
        self._send({"done": {"ok": bool(ok), "text": words(text)}})

    def ask(self, question: str, here: bool, from_order: bool = False) -> None:
        """Shows a question. `here`: may it be answered on the phone?"""
        shown = words(question)
        here = here and shown != KEPT
        with self._lock:
            self._reply, self._from_order = None, from_order
            self._ask = {"id": secrets.token_hex(6), "text": shown if here else KEPT if shown == KEPT else AT_THE_PC, "here": here}
        self._send({"ask": self._ask})

    def asked(self) -> None:
        """The question is over, whoever answered it."""
        with self._lock:
            had, self._ask, self._reply = self._ask, None, None
        if had is not None:
            self._send({"ask": None})

    def reply(self) -> Optional[str]:
        """What the phone answered to the question of the conversation, once."""
        with self._lock:
            got, self._reply = self._reply, None
        return got

    def wait_for_phone(self) -> bool:
        return self._ask is not None and self._ask["here"]

    # ------------------------------------------------------------ phone -> PC
    def heard(self, m: Dict) -> None:
        """One message of the paired phone, on its own thread. Nothing here may wait long."""
        if m.get("stop"):
            self._record("stop", "asked from the paired phone", True)
            if self._control is not None:
                self._control.end("the phone said stop")
            with self._lock:
                self._reply, mine = "no", self._from_order
            if mine:
                self.asked()
            self._stop()
        elif isinstance(m.get("answer"), dict):
            self._answer(str(m["answer"].get("id", "")), m["answer"].get("yes") is True)
        elif isinstance(m.get("order"), str):
            threading.Thread(target=self._order, args=(m["order"],), name="jarvis-phone-order", daemon=True).start()
        elif m.get("look"):
            self.look()
        elif m.get("forget"):
            self._forget()
        elif self._control is not None:
            self._control.heard(m)

    def _answer(self, ident: str, yes: bool) -> None:
        with self._lock:
            if self._ask is None or not self._ask["here"] or self._ask["id"] != ident:
                return  # an old question: a late "yes" must not answer the next one
            mine = self._from_order
            if not mine:
                self._reply = "yes" if yes else "no"
                self._ask = {**self._ask, "here": False}  # once
        self._record("answer", f"{'yes' if yes else 'no'} from the paired phone", True)
        if mine:
            self.asked()
            threading.Thread(target=self._order, args=("yes" if yes else "no", True), name="jarvis-phone-order", daemon=True).start()

    def _order(self, text: str, reply: bool = False) -> None:
        if not self._busy.acquire(blocking=False):
            self.done("I'm still busy with your last order.", False)
            return
        if not reply:  # a new order: it isn't the answer to the question before it
            self._gate.drop()
            if self._from_order:
                self.asked()
        before = self._mood
        self._show("work", self._job)
        try:
            said, ok = self._gate.do(" ".join(text.split())[:300]), self._gate.ok
        except Exception as e:  # nothing a phone sends may end JARVIS
            print(f"[Phone] an order failed: {type(e).__name__}")
            said, ok = "That didn't work. Please look at the PC.", False
        finally:
            self._busy.release()
            if self._mood == "work":
                self._show(before, self._job)
        if said.endswith("Answer yes or no."):
            self.ask(said.removesuffix(" Answer yes or no."), True, from_order=True)
            return
        self.done("JARVIS is here." if said == HELP else said, ok or said == HELP)
