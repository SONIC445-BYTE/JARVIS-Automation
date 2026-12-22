import re
import time
import urllib.parse
from typing import Any, Dict, List

from .adapter_base import ActionSpec, AdapterBase, REQUIRES_ANY_BROWSER
from .gui_backend import GUIBackend

COMPOSE_URL = "https://mail.google.com/mail/?view=cm&fs=1"
_ADDRESS = re.compile(r"[^@\s,;<>]+@[^@\s,;<>]+\.[A-Za-z]{2,}")

class GmailBrowserAdapter(AdapterBase):
    WINDOW_TITLE = "Gmail"
    SITE_NAME = "Gmail"
    REACHES_PEOPLE = True
    GMAIL_URL = "https://mail.google.com/"
    PLATFORM_ALIASES = ["gmail"]
    INSTALL_REQUIREMENT = REQUIRES_ANY_BROWSER
    ACTIONS = [
        ActionSpec("open_app", verbs=["open", "launch", "start"]),
        ActionSpec("close_app", verbs=["close", "quit", "exit"]),
        ActionSpec("send_message", verbs=["send", "email", "mail"], requires_target=True, requires_message=True),
        ActionSpec("read_unread", verbs=["read", "unread", "check"]),
    ]

    def __init__(self, logger, dry_run: bool = False, backend: GUIBackend = None):
        super().__init__(logger=logger, dry_run=dry_run)
        self.backend = backend or GUIBackend()

    def open_app(self) -> bool:
        self.log_action("open_app", {"target": "gmail", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        if self.backend.activate_window(self.WINDOW_TITLE):
            return True
        return self.backend.open_command(f"start {self.GMAIL_URL}")

    def close_app(self) -> bool:
        self.log_action("close_app", {"target": "gmail", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        closed = self.backend.close_window(self.WINDOW_TITLE)
        if not closed:
            self.log_action("close_app_skipped", {"reason": f"{self.WINDOW_TITLE} not found/focused"})
        return closed

    def send_message(self, target: str, message: str) -> bool:
        """Opens Gmail's compose page and puts the text in the box named
        "Message Body". The person presses Send. The text never goes in the
        web address, which Chrome would keep in its history."""
        self.log_action("send_message_start", {"characters": len(message or ""), "dry_run": self.dry_run})
        if self.dry_run:
            return self.draft_ready("Dry run: the email was not prepared or sent.")
        if not (message or "").strip():
            return self.not_drafted("I didn't catch the message, so I didn't do anything.")
        address = (target or "").strip()
        known = bool(_ADDRESS.fullmatch(address))
        url = COMPOSE_URL + (f"&to={urllib.parse.quote(address, safe='@')}" if known else "")
        if not self.open_url_verified(url, expect=r"^Compose\b"):
            return self.not_drafted((self.last_report or "I couldn't open Gmail.") + " Nothing was sent.")
        if self.last_verified is not True:
            return self.not_drafted("I asked Chrome for a new email, but I couldn't see it open. "
                                    "Nothing was typed or sent.")
        from . import any_app
        box, problem = any_app.aim("chrome", "Message Body", any_app.TYPEABLE)
        typed = any_app.type_into(box, message) if box is not None else None
        if typed is None or not typed.ok:
            return self.not_drafted("I opened a new email, but I couldn't put your text in it. Nothing was sent.")
        to = "Check it" if known else "Add who it goes to, check it,"
        return self.draft_ready(f"Your email is written in Gmail, not sent. {to} and press Send yourself.")

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        self.log_action("read_unread", {"limit": limit, "dry_run": self.dry_run})
        if self.dry_run:
            return []
        text = self.backend.read_visible_text().strip()
        if not text:
            return []
        return [{"id": "gmail-0", "from": "inbox", "text": text[:500], "timestamp": time.time()}]
