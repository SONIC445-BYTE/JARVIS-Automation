import os
import subprocess
import time
import urllib.parse
from typing import Any, Dict, List, Optional

from .adapter_base import ActionSpec, AdapterBase, BrowserEquivalent, clean_recipient, requires_app
from . import start_apps
from .gui_backend import GUIBackend
from AgentCore import halt


class WhatsappDesktopAdapter(AdapterBase):
    """
    Example: uses window focus + keyboard sequences.
    """

    WINDOW_TITLE = "WhatsApp"
    REACHES_PEOPLE = True
    PLATFORM_ALIASES = ["whatsapp"]
    INSTALL_REQUIREMENT = requires_app(r"^WhatsApp$", r"\.WhatsAppDesktop$")
    # D12: confirmed live -- "WhatsApp" substring-matches a Chrome window
    # titled "WhatsApp Web" (a browser tab, not this desktop app).
    # activate_window()/close_window() skip windows owned by these
    # processes so open_app()/close_app() can't mistake someone's open
    # browser tab for the real app.
    _BROWSER_PROCESS_NAMES = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe"}
    # Phase 2g: points at the real WhatsAppWebAdapter -- data declaration
    # only. Not yet consulted by anything: resolution_gate.py's Q2 branch
    # stays 2-way until Phase 2g has a handful of real, tested adapters
    # to validate the 3-way branch against (whatsapp_web_adapter.py,
    # telegram_web_adapter.py are the first two).
    BROWSER_EQUIVALENT = BrowserEquivalent(
        url_template="https://web.whatsapp.com", browser_adapter_key="whatsapp_web"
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
        if self.dry_run:
            self.log_action("open_app", {"target": "whatsapp", "dry_run": True})
            return True
        if self.backend.activate_window(self.WINDOW_TITLE, exclude_process_names=self._BROWSER_PROCESS_NAMES):
            time.sleep(0.2)
            self.log_action("open_app", {"target": "whatsapp", "success": True})
            return True
        # Found live: this used to have no fallback at all if no window
        # was already open -- same missing-launch-fallback bug as
        # telegram_desktop_adapter.py, confirmed live there. WhatsApp
        # Desktop is a Microsoft Store (UWP) app though, not a plain
        # .exe -- launched via its AppsFolder shell path
        # (shell:AppsFolder\<PackageFamilyName>!App), not `start <name>`.
        # Looks up the real, installed PackageFamilyName rather than
        # hardcoding one: Store app IDs aren't something this could
        # verify live on this machine (no real WhatsApp Desktop install
        # was found here at all during the audit -- see the
        # AvailabilityChecker false-positive finding this round; the
        # earlier "already installed" result was matching a WhatsApp Web
        # Chrome PWA shortcut, not this app).
        # v3.24 (review N1): INSTALL_REQUIREMENT accepts the Store package
        # and the old classic installer ("WhatsApp"), so launch through
        # the Start-menu entry, which works for both. The Store-package
        # lookup stays as a fallback (exact package name, so WhatsApp
        # Beta isn't picked).
        app_id = start_apps.find_app_id([r"^5319275A\.WhatsAppDesktop_", r"^WhatsApp$"])
        if app_id:
            success = self.backend.open_command(start_apps.launch_command(app_id))
        else:
            pfn = self._find_whatsapp_package_family_name()
            success = bool(pfn) and self.backend.open_command(start_apps.launch_command(f"{pfn}!App"))
        self.log_action("open_app", {"target": "whatsapp", "success": success, "app_id": app_id})
        return success

    @staticmethod
    def _find_whatsapp_package_family_name() -> Optional[str]:
        try:
            result = subprocess.run(
                [
                    "powershell", "-NoProfile", "-Command",
                    "(Get-AppxPackage | Where-Object { $_.Name -eq '5319275A.WhatsAppDesktop' } | "
                    "Select-Object -First 1).PackageFamilyName",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            pfn = result.stdout.strip()
            return pfn or None
        except Exception:
            return None

    def send_message(self, target: str, message: str) -> bool:
        """Prepares the message; never sends it. WhatsApp's own link opens
        with the text filled in and a list of contacts to choose from
        (faq.whatsapp.com/5913398998672934). Before, this pressed Ctrl+F,
        typed the name, pressed Enter twice and hoped it was the right chat;
        it also dropped every Hindi and Bengali letter."""
        self.log_action("send_message_start", {"characters": len(message or ""), "dry_run": self.dry_run})
        who = clean_recipient(target, self.PLATFORM_ALIASES)
        if self.dry_run:
            return self.draft_ready("Dry run: the message was not prepared or sent.")
        if not (message or "").strip():
            return self.not_drafted("I didn't catch the message, so I didn't do anything.")
        halt.check()
        try:
            os.startfile("whatsapp://send?text=" + urllib.parse.quote(message, safe=""))
        except (OSError, AttributeError) as e:  # no WhatsApp to open the link, or not Windows
            self.log_action("send_message_failed", {"reason": type(e).__name__})
            return self.not_drafted("I couldn't open WhatsApp with your message. Nothing was sent.")
        from . import verify
        front = verify.wait_for_front("whatsapp")
        if not front:
            return self.draft_ready("I asked WhatsApp to open with your message, but I can't see it in front. "
                                    "Nothing was sent.")
        # Being in front doesn't prove the text is there: WhatsApp may have been
        # open already, or be asking to sign in (review W2).
        long = " It's long, so check that the end is there." if len(message) > 200 else ""
        return self.draft_ready(f"I asked WhatsApp to open with your message. It is not sent. If you see it there, "
                                f"pick {who or 'the person'}, check it, and press Send yourself.{long}")

    def close_app(self) -> bool:
        if self.dry_run:
            self.log_action("close_app", {"dry_run": True})
            return True
        closed = self.backend.close_window(self.WINDOW_TITLE, exclude_process_names=self._BROWSER_PROCESS_NAMES)
        if not closed:
            self.log_action("close_app_skipped", {"reason": f"{self.WINDOW_TITLE} not found/focused"})
        return closed

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        self.log_action("read_unread", {"limit": limit, "dry_run": self.dry_run})
        if self.dry_run:
            return []
        text = self.backend.read_visible_text()
        if not text:
            return []
        return [{"id": "wa-0", "from": "contact", "text": text[:500], "timestamp": time.time()}]
