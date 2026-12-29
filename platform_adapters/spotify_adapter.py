"""
Phase 2d: ported from AgentCore/platform_adapters/spotify (audit
class-b -- real search URL, but the "click Play on first result" step
was commented out entirely). This is the genuine UIScanner use case
among the 11 ported adapters: unlike Gmail/Twitter's fixed Ctrl+Enter
shortcut, there is no fixed keyboard shortcut for "play this specific
search result" -- its position depends on page state, so it has to be
found for real via AgentCore.ui_perception.UIScanner
(platform_adapters/element_finder.py), not guessed. See Phase 2c-prime
investigation and docs/adapter_audit.md.
"""
from __future__ import annotations

import re
import time
from typing import Any, Dict, List

from .adapter_base import ActionSpec, AdapterBase, extract_query, REQUIRES_CHROME, for_the_web
from .gui_backend import GUIBackend
from AgentCore import halt

SEARCH_URL = "https://open.spotify.com/search/"


class SpotifyAdapter(AdapterBase):
    WINDOW_TITLE = "Spotify"
    PLATFORM_ALIASES = ["spotify"]
    SITE_NAME = "Spotify"
    PAGE_TITLE_PATTERN = r"^Spotify$|^Spotify\s+[\-\u2013\u2014]\s+Web Player\b|\|\s*Spotify$"
    INSTALL_REQUIREMENT = REQUIRES_CHROME
    ACTIONS = [
        ActionSpec("open_app", verbs=["open", "launch", "start"]),
        ActionSpec("close_app", verbs=["close", "quit", "exit"]),
        ActionSpec("send_message", verbs=["search"], requires_target=True, requires_message=True),
        ActionSpec("play", verbs=["play"], requires_message=True),
    ]

    def __init__(self, logger, dry_run: bool = False, backend: GUIBackend = None):
        super().__init__(logger=logger, dry_run=dry_run)
        self.backend = backend or GUIBackend()

    def open_app(self) -> bool:
        return self._navigate("https://open.spotify.com")

    def close_app(self) -> bool:
        self.log_action("close_app", {"target": "spotify", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        return self.close_site_tab()

    def send_message(self, target: str, message: str) -> bool:
        query = extract_query(target, message, self.PLATFORM_ALIASES)
        if not query:
            self.log_action("send_message_failed", {"reason": "no query extracted", "target": target, "message": message})
            return False
        return self._navigate(SEARCH_URL + for_the_web(query))

    def play(self, target: str = "", message: str = "") -> bool:
        """Search, then find and click the real "Play" element on the
        results page -- honest failure (returns False) if it can't be
        found, never a fake/simulated success. extract_query filters out
        the platform alias / raw-command-echoed-back placeholder values
        found via adversarial testing on "play despacito on spotify"."""
        query = extract_query(target, message, self.PLATFORM_ALIASES)
        self.log_action("play_start", {"query": query, "dry_run": self.dry_run})
        if not query:
            self.log_action("play_failed", {"reason": "no query extracted", "target": target, "message": message})
            return False
        if self.dry_run:
            return True
        if not self._navigate(SEARCH_URL + for_the_web(query)):
            return False
        halt.sleep(2.0)  # allow search results to render
        # It used to click the first thing on screen containing "play", with the
        # mouse, whatever was in front ("Play voice message" in WhatsApp; review
        # K3). Now: one button named exactly "Play", in Chrome, on this page.
        from . import any_app, verify
        page = verify.page_part(verify.active_title() or "")
        if verify.front_process() != "chrome" or not re.search(self.PAGE_TITLE_PATTERN, page or "", re.IGNORECASE):
            return self.outcome(f"I searched Spotify for {query}, but it isn't in front, so I didn't press Play.", False)
        button, _ = any_app.aim("chrome", "Play", any_app.PRESSABLE)
        pressed = any_app.press(button) if button is not None else None
        if pressed is None or not pressed.ok:
            return self.outcome(f"Spotify is showing results for {query}. I can't tell which Play button is the right "
                                "one, so please press it.", False)
        return self.outcome(f"I pressed Play on Spotify for {query}, but I can't hear whether music started.", None)

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        return []  # not applicable; not declared in ACTIONS

    def _navigate(self, url: str) -> bool:
        # Phase 6: shared, checked page opening (adapter_base.open_url_verified).
        return self.open_url_verified(url)
