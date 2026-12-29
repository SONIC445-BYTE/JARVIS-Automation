"""JARVIS and the paired phone, put together: the line (link.py), what it may do (door.py)
and "take control" (control.py). Nothing listens in the Wi-Fi until a phone was paired at
this PC, or is being paired right now.
"""
from __future__ import annotations

import sys
import threading
from typing import Callable, Optional

from AgentCore import halt

from . import control, door, link

current: Optional["Companion"] = None  # for the voice orders in AgentCore/skills/my_phone.py


def show_on_screen(title: str, text: str) -> None:
    """A window of Windows itself; it waits for OK on a thread of its own."""
    if sys.platform != "win32":
        print(f"[Phone] {title}: (shown on the screen)")
        return
    import ctypes
    threading.Thread(target=lambda: ctypes.WinDLL("user32").MessageBoxW(None, text, title, 0x50040), name="jarvis-phone-code", daemon=True).start()


class Companion:
    def __init__(self, router, run_action: Callable, run_skill: Callable, record: Callable[[str, str, bool], None],
                 tell: Callable[[str], None] = lambda text: None, free: Callable[[], bool] = lambda: True,
                 folder=None, port: int = link.PORT, screen: Optional[control.Screen] = None):
        global current
        self._tell = tell
        self.server = link.Server(heard=lambda m: self.door.heard(m), came=lambda: self.door.look(), left=self._left, paired=self._paired, folder=folder, port=port)
        self.control = control.Control(self.server.send, self._picture, record, free, screen)
        self.door = door.Door(self.server.send, router, run_action, run_skill, record, self._stop, self._forget_me, self.control)
        self._record, self._listening = record, False
        current = self
        if self.server.keys.phone():
            self._listen()

    # -- for jarvis.py
    def here(self) -> bool:
        """Is the phone on the line, and may it answer the question that is open?"""
        return self.server.line is not None and self.door.wait_for_phone()

    def stop(self) -> None:
        self.control.end("JARVIS was closed")
        self.server.stop()

    # -- for the voice orders
    def pair(self) -> str:
        """Shows a code on this screen. The answer is spoken, so the code is not in it."""
        if not self._listen():
            return "I can't be reached in the Wi-Fi: another program uses my place, or Windows didn't allow it."
        code = self.server.show_code()
        show_on_screen("JARVIS: pair your phone", "In the JARVIS app on your phone, open \"My PC\" and type this code:\n\n"
                       f"        {'  '.join(code[i:i + 4] for i in range(0, 16, 4))}\n\n"
                       "It works for 5 minutes, and only once. Both must be in the same Wi-Fi.\n"
                       "If Windows asks, allow JARVIS on private networks.\n\n"
                       f"If the app can't find this PC, type this address as well:  {'  or  '.join(link.addresses()) or 'not in any network'}")
        self._record("pair", "a code for a phone was shown on the screen", True)
        return "The code is on this screen. Type it in the JARVIS app on your phone, under My PC. It works for five minutes."

    def phone(self) -> str:
        return (self.server.keys.phone() or {}).get("name", "")

    def forget(self) -> bool:
        self.control.end("the phone was forgotten")
        had = self.server.keys.forget()
        self.server.stop()
        self._listening = False
        if had:
            self._record("forget", "the paired phone was forgotten", True)
        return had

    # -- inside
    def _listen(self) -> bool:
        if self._listening:
            return True
        try:
            self.server.start()
            self._listening = True
        except Exception as e:  # the port is taken, or no certificate could be made
            print(f"[Phone] can't listen: {type(e).__name__}")
        return self._listening

    def _picture(self, jpeg: bytes, about) -> None:
        line = self.server.line
        if line is None:
            raise ConnectionError("no phone")
        line.picture(jpeg, about)

    def _left(self) -> None:
        self.control.end("the phone is gone")

    def _stop(self) -> None:
        if halt.at_work():
            halt.tell("the phone")

    def _forget_me(self) -> None:
        self.forget()
        self._tell("The phone ended the pairing. I've forgotten it.")

    def _paired(self, name: str) -> None:
        self._record("pair", f"a phone named {name} was paired", True)
        self._tell(f"A phone is now paired with this PC: {name}. If that wasn't you, say: forget my phone.")
