"""What a paired phone may ask for, and what goes back to it.

Answers travel through Telegram's computers, so they are fixed sentences. What is
on the screen, in a note, in a message or about a patient never goes into one;
"what does it say?" is answered with "look at the PC".

  runs at once          open an app; the weather; is JARVIS there
  asks first, then runs a reminder, the volume, closing an app
  never                 everything else: typing, sending, reading messages, pressing
                        buttons, files, hospital records, patient lists, code

The owner's rule (channel row 15) allows opening, navigating and reading alone.
Navigating is left out here: a search can carry a patient's name to a website,
and nobody at the phone can see what happens.
"""
from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass
from typing import Callable, Optional

from AgentCore.agent_loop import CLOSE, OPEN, _classify_action

#: Skills, and how their answer may be told.
_AT_ONCE = {"weather"}
_AFTER_A_YES = {"reminders": "The reminder is set.", "alarm": "The alarm is set.", "volume_set": "The volume is changed.",
                "volume_step": "The volume is changed.", "mute": "Done."}
LATE = 120  # seconds; Telegram keeps messages while the PC is off
NOT_FROM_A_PHONE = "I don't do that from a phone. Please do it at the PC."
HELP = ("From here I can open an app, tell the weather, set a reminder or an alarm, change the volume, and close an app. "
        "Please don't write a patient's name or details: these messages travel through Telegram's computers. Send 'lock' to end.")


class Busy(Exception):
    """Someone at the PC is talking to JARVIS."""


@dataclass
class Asked:
    """One message, as it came."""
    person: int
    private: bool
    text: str
    sent: float


class Gate:
    def __init__(self, login, router, run_action: Callable, run_skill: Callable,
                 record: Callable[[str, str, bool], None] = lambda what, why, ok: None, now=time.time):
        self.login, self.router, self.run_action, self.run_skill = login, router, run_action, run_skill
        self.record, self._now, self._waiting, self.ok = record, now, None, False

    def answer(self, m: Asked) -> Optional[str]:
        """What to send back, or None for silence. A stranger always gets silence:
        an answer would tell him that there is something here."""
        text = " ".join((m.text or "").split())
        text = re.sub(r"\d", lambda d: str(unicodedata.digit(d.group())), text)  # a phone may write codes in Bengali digits
        if not m.private or not text or len(text) > 300:
            return None
        pairing = re.fullmatch(r"/?pair (\d{8})", text, re.I)
        if pairing:
            ok = self.login.pair(m.person, pairing.group(1))
            self.record("pair", "a phone asked to be paired", ok)
            return "This phone is paired. Send the six-digit code from your authenticator app to begin." if ok else None
        if not self.login.is_paired(m.person):
            self.record("message", "from someone who isn't paired", False)
            return None
        if self._now() - m.sent > LATE:
            self._waiting = None
            return "That message reached me late, so I didn't do it. Send a fresh code if you still want it."
        if re.fullmatch(r"\d{6}", text):
            ok = self.login.open(m.person, text)
            self.record("login", "a one-time code", ok)
            wait = self.login.locked_for()
            return HELP if ok else f"Too many wrong codes. Try again in {wait // 60 + 1} minutes." if wait else "That code isn't right, or it was already used."
        if not self.login.is_open(m.person):
            self._waiting = None
            return "Send the six-digit code from your authenticator app first."
        if text.lower().strip("/.! ") in ("lock", "stop", "log out", "logout"):
            self.login.close()
            self._waiting = None
            return "Locked."
        return self.do(text)

    def drop(self) -> None:
        """Forgets the order that waits for a yes."""
        self._waiting = None

    def do(self, text: str) -> str:
        """An order, or the yes to the last one, from a phone that is known to be the owner's.
        `ok` tells afterwards whether something was done."""
        waiting, self._waiting, self.ok = self._waiting, None, False
        if waiting is not None:
            if text.lower().strip(".! ") not in ("yes", "y", "yes please", "ok", "okay"):
                return "Okay, I didn't do it."
            if self._now() > waiting[1]:
                return "That was too long ago, so I didn't do it. Please ask again."
            return self._run(*waiting[0])
        if text.lower().strip("/.!? ") in ("help", "start", "hello", "hi", "are you there", "status"):
            return HELP
        got = self.router.classify(text)
        if got.handler == "skill":
            name = got.extracted_entities.get("skill", "")
            if name in _AT_ONCE:
                return self._run("skill", name, text)
            if name in _AFTER_A_YES:
                self._waiting = (("skill", name, text), self._now() + LATE)
                return f"Do this at the PC: {text}? Answer yes or no."
            return NOT_FROM_A_PHONE
        intent = got.extracted_entities.get("resolved_intent") if got.handler == "action" else None
        kind = _classify_action(intent.adapter, intent.action) if intent is not None else ""
        # The words must BE the order: "open whatsapp and send it" is more than opening.
        plain = re.fullmatch(r"(?:please )?(?:open|launch|start|close|quit|exit) (?:the |my )?[\w ]{2,40}", text, re.I)
        if intent is None or not plain or intent.action not in ("open_app", "close_app") or re.search(r"\b(?:and|then)\b", text, re.I):
            return NOT_FROM_A_PHONE
        if kind == OPEN:
            return self._run("action", intent.action, intent)
        if kind == CLOSE:
            self._waiting = (("action", intent.action, intent), self._now() + LATE)
            return f"Do this at the PC: {text}? Answer yes or no."
        return NOT_FROM_A_PHONE

    def _run(self, how: str, name: str, what) -> str:
        try:
            ok, seen, said = self.run_skill(what) if how == "skill" else self.run_action(what)
        except Busy:
            return "Someone is using JARVIS at the PC right now, so I didn't do it. Try again in a minute."
        except Exception as e:
            ok, seen, said = False, False, ""
            print(f"[Remote] {name} failed: {type(e).__name__}")
        self.ok = bool(ok)
        self.record(name, "asked from the paired phone", ok)
        if not ok:
            return "That didn't work. Please look at the PC."
        if name in _AT_ONCE:
            return said[:300]  # the weather of a town: nothing from this PC
        done = _AFTER_A_YES.get(name) or ("It's open." if name == "open_app" else "It's closed.")
        return done if seen else "I did it, but I couldn't see for certain that it worked."
