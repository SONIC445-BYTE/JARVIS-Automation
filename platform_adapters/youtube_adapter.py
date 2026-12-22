"""
Phase 2d: ported from AgentCore/platform_adapters/youtube (audit
class-b -- real search URL, but "play_video"'s click-through was a
no-op `pass`). Same genuine UIScanner use case as Spotify: no fixed
keyboard shortcut exists for "play this specific search result", so the
first result is found for real via UIScanner rather than guessed. See
Phase 2c-prime investigation and docs/adapter_audit.md.
"""
from __future__ import annotations

import re
import time
import urllib.parse
from typing import Any, Dict, List

from .adapter_base import ActionSpec, AdapterBase, extract_query, REQUIRES_CHROME
from .gui_backend import GUIBackend

SEARCH_URL = "https://www.youtube.com/results?search_query="


WATCH_URL = "https://www.youtube.com/watch?v="
_VIDEO_ID_RX = re.compile(r'"videoId":"([A-Za-z0-9_-]{11})"')


def first_video_id(query: str, fetch=None):
    """First video ID on YouTube's results page for `query`, or None."""
    url = SEARCH_URL + urllib.parse.quote(query)
    try:
        if fetch is None:
            import requests
            html = requests.get(url, timeout=8, headers={"Accept-Language": "en"}).text
        else:
            html = fetch(url)
    except Exception:
        return None
    m = _VIDEO_ID_RX.search(html or "")
    return m.group(1) if m else None


class YouTubeAdapter(AdapterBase):
    WINDOW_TITLE = "YouTube"
    PLATFORM_ALIASES = ["youtube"]
    SITE_NAME = "YouTube"
    PAGE_TITLE_PATTERN = r"(^| - )YouTube$"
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
        return self._navigate("https://www.youtube.com")

    def close_app(self) -> bool:
        self.log_action("close_app", {"target": "youtube", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        closed = self.backend.close_window(self.WINDOW_TITLE)
        if not closed:
            self.log_action("close_app_skipped", {"reason": f"{self.WINDOW_TITLE} not found/focused"})
        return closed

    def send_message(self, target: str, message: str) -> bool:
        query = extract_query(target, message, self.PLATFORM_ALIASES)
        if not query:
            self.log_action("send_message_failed", {"reason": "no query extracted", "target": target, "message": message})
            return False
        return self._navigate(SEARCH_URL + urllib.parse.quote(query))

    def play(self, target: str = "", message: str = "") -> bool:
        """Find the first real video for the query and open it, then check
        the window title shows a video (Phase 6, live-run D36).

        The old version clicked "the first clickable element on screen".
        The screen scanner can't see inside Chrome's page, so on
        2026-12-22 that first element was the Windows Start button: the
        Start menu opened, YouTube never played, and JARVIS said OK.
        Sends only the search words to youtube.com, the same thing
        typing them into YouTube would send."""
        query = extract_query(target, message, self.PLATFORM_ALIASES)
        self.log_action("play_start", {"query": query, "dry_run": self.dry_run})
        if not query:
            self.log_action("play_failed", {"reason": "no query extracted", "target": target, "message": message})
            return False
        if self.dry_run:
            return True
        video_id = first_video_id(query)
        if not video_id:
            opened = self.open_url_verified(SEARCH_URL + urllib.parse.quote(query))
            self.report(f"I opened YouTube results for {query}, but couldn't pick a video to play."
                        if opened else self.last_report, verified=False)
            return False
        if not self.open_url_verified(WATCH_URL + video_id, expect=r".+ - YouTube$"):
            return False
        from . import verify
        results_title = f"{query} - YouTube".lower()
        end = time.time() + 12
        while time.time() < end:
            title = verify.wait_for_active_page(r".+ - YouTube$", timeout=1)
            if title is None:
                break
            if title and title.lower() != results_title:
                name = title.rsplit(' - YouTube', 1)[0][:70]
                # 3rd recorded run: the video page opened but YouTube showed
                # "Sign in to confirm you're not a bot" over the player, and
                # JARVIS said "Playing". The title proves the page opened,
                # not that it plays -- say only what was seen.
                page = verify.window_text(r"YouTube") or ""
                if re.search(r"not a bot|confirm (that )?you.?re not", page, re.IGNORECASE):
                    self.report(f"I opened the YouTube video {name}, but YouTube is asking to sign in to "
                                f"confirm you're not a bot, so it isn't playing.", verified=False)
                    return False
                self.report(f"I opened the YouTube video: {name}.", verified=True)
                return True
            time.sleep(0.5)
        self.report(f"I opened a {query} video on YouTube, but couldn't confirm from the screen that it's playing.")
        return True

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        return []  # not applicable; not declared in ACTIONS

    def _navigate(self, url: str) -> bool:
        # Phase 6: shared, checked page opening (adapter_base.open_url_verified).
        return self.open_url_verified(url)
