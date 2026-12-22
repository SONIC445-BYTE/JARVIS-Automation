import os
import time
from typing import Any, Dict, List

from .adapter_base import ActionSpec, AdapterBase, BrowserEquivalent, requires_app
from . import start_apps
from .gui_backend import GUIBackend


class TelegramDesktopAdapter(AdapterBase):
    WINDOW_TITLE = "Telegram"
    REACHES_PEOPLE = True
    PLATFORM_ALIASES = ["telegram"]
    INSTALL_REQUIREMENT = requires_app(r"^Telegram Desktop\b", r"\.TelegramDesktop$")
    # D12: same false-positive class confirmed live for WhatsApp's
    # "WhatsApp"/"WhatsApp Web" collision -- see
    # whatsapp_desktop_adapter.py. Applied here too since the mechanism
    # (WINDOW_TITLE substring-matching a browser tab for the same web
    # service) is identical, even though no live collision was found for
    # Telegram specifically on this machine.
    _BROWSER_PROCESS_NAMES = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}
    # Phase 2g: data declaration only, see whatsapp_desktop_adapter.py's
    # comment on this same field for the standing rule.
    BROWSER_EQUIVALENT = BrowserEquivalent(
        url_template="https://web.telegram.org/k/", browser_adapter_key="telegram_web"
    )
    ACTIONS = [
        ActionSpec("open_app", verbs=["open", "launch", "start"]),
        ActionSpec("close_app", verbs=["close", "quit", "exit"]),
        ActionSpec("send_message", verbs=["send", "message", "text"], requires_target=True, requires_message=True),
        ActionSpec("read_unread", verbs=["read", "unread", "check"]),
    ]

    def __init__(self, logger, dry_run: bool = False, backend: GUIBackend = None):
        super().__init__(logger=logger, dry_run=dry_run)
        self.backend = backend or GUIBackend()

    def open_app(self) -> bool:
        self.log_action("open_app", {"target": "telegram", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        # Found live: this used to only try activate_window(), with no
        # fallback to actually launch the app -- every other adapter
        # (text_editor/browser/calculator/gmail_browser directly,
        # amazon/google/spotify/twitter/youtube via their shared
        # _navigate() helper) falls back to a real launch command when
        # no window is found. A freshly-installed Telegram with no prior
        # window silently failed to open at all. Confirmed live: the
        # non-Store Telegram Desktop installer always places the exe at
        # %APPDATA%\Telegram Desktop\Telegram.exe.
        if self.backend.activate_window(self.WINDOW_TITLE, exclude_process_names=self._BROWSER_PROCESS_NAMES):
            return True
        # v3.24 (review N1): INSTALL_REQUIREMENT accepts both the website
        # installer and the Store package, so launching must cover both.
        # The website installer's exe is used when present; otherwise the
        # Start-menu entry (works for either install type).
        exe = os.path.expandvars(r"%APPDATA%\Telegram Desktop\Telegram.exe")
        if os.path.isfile(exe):
            return self.backend.open_command(f'start "" "{exe}"')
        app_id = start_apps.find_app_id([r"\.TelegramDesktop_", r"^Telegram\b"])
        if not app_id:
            self.log_action("open_app_failed", {"target": "telegram", "reason": "no Telegram.exe and no Start-menu entry"})
            return False
        return self.backend.open_command(start_apps.launch_command(app_id))

    def close_app(self) -> bool:
        self.log_action("close_app", {"target": "telegram", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        closed = self.backend.close_window(self.WINDOW_TITLE, exclude_process_names=self._BROWSER_PROCESS_NAMES)
        if not closed:
            self.log_action("close_app_skipped", {"reason": f"{self.WINDOW_TITLE} not found/focused"})
        return closed

    def send_message(self, target: str, message: str) -> bool:
        """Opens Telegram and stops. Telegram's share link needs a web link
        as well as text (core.telegram.org/api/links), and its window shows
        no box names, so JARVIS can't tell the search box from an open chat.
        Before, it typed the name and message blind and pressed Enter."""
        self.log_action("send_message_start", {"characters": len(message or ""), "dry_run": self.dry_run})
        if self.dry_run:
            return self.draft_ready("Dry run: the message was not prepared or sent.")
        opened = self.open_app()
        return self.not_drafted(("I opened Telegram, but" if opened else "I couldn't open Telegram, and")
                                + " I can't write messages in it safely yet, because I can't see whose chat is open. "
                                  "Nothing was typed or sent.")

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        self.log_action("read_unread", {"limit": limit, "dry_run": self.dry_run})
        if self.dry_run:
            return []
        text = self.backend.read_visible_text().strip()
        if not text:
            return []
        return [{"id": "tg-0", "from": "chat", "text": text[:500], "timestamp": time.time()}]
