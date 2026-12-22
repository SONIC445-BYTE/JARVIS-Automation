"""
Phase 2d: ported from AgentCore/platform_adapters/twitter (audit
class-b -- real compose-intent URL, but never completed the actual
"post" verb; detect_ui also checked `"x" in title`, which matches
almost any window title). Fixed here with Twitter/X's real Ctrl+Enter
post shortcut (same convention as Gmail's Ctrl+Enter send) -- no
coordinate-based clicking needed. The daemon contract has no detect_ui
concept, so that specific bug doesn't carry over.
"""
from __future__ import annotations

import urllib.parse
from typing import Any, Dict, List

from .adapter_base import ActionSpec, AdapterBase, extract_query, REQUIRES_CHROME
from .gui_backend import GUIBackend

COMPOSE_URL = "https://twitter.com/intent/tweet?text="


class TwitterAdapter(AdapterBase):
    WINDOW_TITLE = "Twitter"
    REACHES_PEOPLE = True
    # "tweet" included so "post a tweet saying X" resolves without the
    # user having to say "twitter" explicitly -- a natural phrasing gap
    # found via testing, not from the original audit folder.
    PLATFORM_ALIASES = ["twitter", "twitter/x", "tweet"]
    SITE_NAME = "X (Twitter)"
    PAGE_TITLE_PATTERN = r"(^|\W)X($|\W)|Twitter"
    INSTALL_REQUIREMENT = REQUIRES_CHROME
    ACTIONS = [
        ActionSpec("open_app", verbs=["open", "launch", "start"]),
        ActionSpec("close_app", verbs=["close", "quit", "exit"]),
        ActionSpec("send_message", verbs=["post", "tweet"], requires_message=True),
    ]

    def __init__(self, logger, dry_run: bool = False, backend: GUIBackend = None):
        super().__init__(logger=logger, dry_run=dry_run)
        self.backend = backend or GUIBackend()

    def open_app(self) -> bool:
        return self._navigate("https://twitter.com")

    def close_app(self) -> bool:
        self.log_action("close_app", {"target": "twitter", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        closed = self.backend.close_window(self.WINDOW_TITLE)
        if not closed:
            self.log_action("close_app_skipped", {"reason": f"{self.WINDOW_TITLE} not found/focused"})
        return closed

    def send_message(self, target: str, message: str) -> bool:
        """Opens X's own compose page with the text filled in. The person
        presses Post. (It used to press Ctrl+Enter in whatever was in front.)"""
        text = extract_query(target, message, self.PLATFORM_ALIASES)
        self.log_action("send_message_start", {"characters": len(text or ""), "dry_run": self.dry_run})
        if not text:
            return self.not_drafted("I didn't catch what to post, so I didn't do anything.")
        if self.dry_run:
            return self.draft_ready("Dry run: the post was not prepared or published.")
        if not self._navigate(COMPOSE_URL + urllib.parse.quote(text)):
            return self.not_drafted((self.last_report or "I couldn't open X.") + " Nothing was posted.")
        if self.last_verified is not True:
            return self.draft_ready("I asked Chrome to open a new post on X with your text, but I couldn't check it. "
                                    "Nothing was posted.")
        # The title is the same on X's sign-in page, so this can't say the text is there.
        return self.draft_ready("I opened a new post on X with your text. If X wants you to sign in, do that first. "
                                "It is not published: check it and press Post yourself.")

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        return []  # not applicable; not declared in ACTIONS

    def _navigate(self, url: str) -> bool:
        # Phase 6: shared, checked page opening (adapter_base.open_url_verified).
        return self.open_url_verified(url)
