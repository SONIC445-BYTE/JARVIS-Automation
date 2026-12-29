from __future__ import annotations

import re
import sys
import time
import urllib.parse
from typing import Any, Dict, List

from .adapter_base import ActionSpec, AdapterBase, REQUIRES_CHROME, for_the_web
from .gui_backend import GUIBackend


class BrowserAdapter(AdapterBase):
    WINDOW_TITLE = "Chrome"
    PROGRAMS = ('chrome.exe',)
    PLATFORM_ALIASES = ["browser", "chrome"]
    SITE_NAME = "the page"
    INSTALL_REQUIREMENT = REQUIRES_CHROME
    ACTIONS = [
        # new_tab/close_tab declared before open_app/close_app: "close tab"
        # must not be shadowed by close_app's single-word "close" verb --
        # first-match-wins in CommandRouter, so the more specific
        # multi-word verb needs to be checked first. See
        # docs/command_architecture.md.
        ActionSpec("new_tab", verbs=["new tab"]),
        ActionSpec("close_tab", verbs=["close tab"]),
        ActionSpec("open_app", verbs=["open", "launch", "start"]),
        ActionSpec("close_app", verbs=["close", "quit", "exit"]),
        ActionSpec("send_message", verbs=["go to", "navigate to", "search"], requires_target=True),
        ActionSpec("read_unread", verbs=["read"]),
    ]

    def __init__(self, logger, dry_run: bool = False, backend: GUIBackend = None):
        super().__init__(logger=logger, dry_run=dry_run)
        self.backend = backend or GUIBackend()

    def open_app(self) -> bool:
        self.log_action("open_app", {"target": "browser", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        if self.backend.activate_window(self.WINDOW_TITLE, programs=self.PROGRAMS):
            return self.outcome("Chrome is open.", True)
        if sys.platform == "darwin":
            return self.backend.open_command("open -a 'Google Chrome'")
        if sys.platform.startswith("linux"):
            return self.backend.open_command("google-chrome")
        if not self.backend.open_command("start chrome"):
            return self.outcome("I couldn't start Chrome.", False)
        from . import verify
        if verify.wait_for_front("chrome"):
            return self.outcome("Chrome is open.", True)
        return self.outcome("I started Chrome, but I didn't see it come to the front.", None)

    def close_app(self) -> bool:
        self.log_action("close_app", {"target": "browser", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        closed = self.backend.close_window(self.WINDOW_TITLE, programs=self.PROGRAMS)
        if not closed:
            self.log_action("close_app_skipped", {"reason": f"{self.WINDOW_TITLE} not found/focused"})
        return closed

    def send_message(self, target: str, message: str) -> bool:
        """Open a site or search the web, then check the page (review B1).
        The old version pressed Ctrl+L and typed into whatever window had
        focus, sent the search text un-encoded, and never checked."""
        self.log_action("send_message_start", {"characters": len(target or "") + len(message or ""), "dry_run": self.dry_run})
        t = (target or "").strip()
        if t.lower().startswith(("http://", "https://")) or re.fullmatch(r"[A-Za-z0-9-]+(\.[A-Za-z0-9-]+)+(/\S*)?", t):
            url = t if t.lower().startswith(("http://", "https://")) else "https://" + t
            host = urllib.parse.urlsplit(url).netloc.lower()
            # Re-review: a real page title, in a browser window -- not New Tab,
            # and not the bare address Chrome shows as the title of its
            # "can't be reached" error page.
            expect = (rf"^(?!New Tab$)(?!(www\.)?{re.escape(host.removeprefix('www.'))}(/.*)?$)"
                      rf"(?!.*(can.t be reached|no internet|took too long|ERR_)).+")
        else:
            query = (message or ("" if t.lower() in self.PLATFORM_ALIASES else t)).strip()
            if not query:
                self.report("I didn't catch which site to open or what to search for.", verified=False)
                return False
            url = "https://www.google.com/search?q=" + for_the_web(query)
            expect = rf"^{re.escape(query)} - Google Search$"
        if self.dry_run:
            return True
        return self.open_url_verified(url, expect=expect)

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        self.log_action("read_unread", {"limit": limit, "dry_run": self.dry_run})
        if self.dry_run:
            return []
        text = self.backend.read_visible_text().strip()
        if not text:
            return []
        return [{"id": "browser-0", "from": "visible_window", "text": text[:500], "timestamp": time.time()}]

    def new_tab(self, target: str = "", message: str = "") -> bool:
        """Ported from AgentCore/platform_adapters/chrome (class-a, real).
        Ctrl+T is Chrome's real, reliable new-tab shortcut -- no
        coordinate-based clicking needed. target/message unused --
        custom actions are called uniformly as method(target, message)."""
        self.log_action("new_tab", {"dry_run": self.dry_run})
        if self.dry_run:
            return True
        if not self.open_app():
            return False
        return self._tab_key("t", +1, "I opened a new tab.")

    def close_tab(self, target: str = "", message: str = "") -> bool:
        """Ctrl+W is Chrome's real, reliable close-tab shortcut."""
        self.log_action("close_tab", {"dry_run": self.dry_run})
        if self.dry_run:
            return True
        # It used to press Ctrl+W in whatever window was in front.
        if not self.backend.activate_window(self.WINDOW_TITLE, programs=self.PROGRAMS):
            return self.outcome("Chrome isn't open in front, so I closed nothing.", False)
        return self._tab_key("w", -1, "I closed the tab.")

    def _tabs(self):
        """How many tabs Chrome shows, or None if it can't be read."""
        try:
            from platform_adapters import any_app
            w, _ = any_app.find_window("google chrome")
            return len(any_app.controls(w, ("TabItem",))) if w is not None else None
        except Exception:
            return None

    def _tab_key(self, key: str, change: int, done: str) -> bool:
        import time as _t
        from platform_adapters import verify
        # The keys go to whatever is in front, so that must BE Chrome, not a
        # window with "chrome" in its title (review M2).
        for _ in range(20):
            if verify.front_process() == "chrome":
                break
            _t.sleep(0.25)
        else:
            return self.outcome("Chrome isn't the window in front, so I pressed nothing.", False)
        before = self._tabs()
        if verify.front_process() != "chrome":  # again: reading the tabs takes time (review F2)
            return self.outcome("Chrome isn't the window in front, so I pressed nothing.", False)
        self.backend.hotkey("ctrl", key)
        if before is None:
            return self.outcome(done[:-1] + ", but I couldn't check it.", None)
        for _ in range(10):
            _t.sleep(0.3)
            now = self._tabs()
            if now == before + change or (change < 0 and before == 1 and now is None):
                return self.outcome(done, True)
        return self.outcome("I pressed the keys, but the number of tabs didn't change.", False)
