import sys
import time
import urllib.parse
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
import re
from typing import Any, Dict, List, Optional


def for_the_web(words: str) -> str:
    """Words as part of a web address. Raises StaysHere when they are about a patient, so no
    connector can put them into a search or a public post without this gate."""
    from AgentCore import stays_here
    return urllib.parse.quote(stays_here.check(words, stays_here.SAID))


def send_or_draft(adapter, target: str, message: str) -> tuple:
    """(ok, drafted) for a send_message. A connector that reaches people may
    only prepare a message; anything else it claims is a failure. Every engine
    that runs connectors goes through here (review W3)."""
    people = getattr(adapter, "REACHES_PEOPLE", False) is True
    if people:
        adapter.drafted = False
    ok = bool(adapter.send_message(target, message))
    if not people:
        return ok, False
    drafted = ok and getattr(adapter, "drafted", False) is True
    return drafted, drafted


@dataclass
class BrowserEquivalent:
    """
    Declares that this platform's requested action can also be performed
    via a browser (Phase 2g), for use when the native app isn't
    installed. Phase 2c-prime groundwork only -- NOT wired into
    resolution_gate.py's Q2 branch yet (stays a plain install-or-nothing
    offer until Phase 2g has real, verified adapters to activate the
    3-way branch against). See docs/resolution_gate.md.
    """
    url_template: str        # e.g. "https://web.whatsapp.com"
    browser_adapter_key: str  # key into the Phase 2g browser-adapter registry


@dataclass
class ActionSpec:
    """
    Declares one action an adapter supports and the natural-language verbs
    that trigger it. This is what lets a platform's action set grow (e.g.
    Netflix play/pause) without touching central router code -- adapters
    declare what they support, CommandRouter only resolves against those
    declarations. See docs/command_architecture.md.
    """
    name: str
    verbs: List[str]
    requires_target: bool = False
    requires_message: bool = False


def clean_recipient(target: str, platform_aliases: List[str]) -> str:
    """The person's name as said, on one line, or "" when the router only had
    the app's name. A line break in a name was typed as Enter (review W1)."""
    t = " ".join((target or "").split())
    return "" if t.lower() in {a.lower() for a in platform_aliases} else t


def extract_query(target: str, message: str, platform_aliases: List[str], raw_text: str = "") -> str:
    """
    Pick whichever of target/message is genuine extracted content for a
    search/play/post-style action, filtering out placeholder values that
    signal extraction failed rather than the user genuinely wanting to
    search for that literal text:
      - empty
      - exactly equal to one of this platform's own aliases (the
        CommandRouter fallback value when no real target was extracted)
      - the entire raw command echoed back verbatim (extraction found no
        marker at all and gave up)

    Returns "" if neither target nor message is usable -- callers must
    treat that as an honest failure (return False / report "I didn't
    understand what to search for"), never proceed with a bad value.
    Found via adversarial testing on "play despacito on spotify" and
    "search google for X" resolving to garbage/alias values instead of
    the real query -- see docs/command_architecture.md.
    """
    aliases_lower = {a.lower() for a in platform_aliases}
    raw_lower = raw_text.strip().lower()

    def is_real(value: str) -> bool:
        if not value:
            return False
        value_lower = value.strip().lower()
        if value_lower in aliases_lower:
            return False
        if raw_lower and value_lower == raw_lower:
            return False
        return True

    if is_real(message):
        return message.strip()
    if is_real(target):
        return target.strip()
    return ""


# What must be on this PC for a connector to work (D25). Checked by
# AvailabilityChecker.is_available(). Before D25, install detection reused the
# speech aliases as plain substrings of installed-app names, so "browser"
# matched .NET's "browser-wasm" runtimes, "google" matched "Google Chrome" by
# luck, and a web connector like YouTube matched nothing and read as "not
# installed". Patterns are matched case-insensitively against the real names
# Windows reports (uninstall DisplayName, or Store package Name) -- see the
# CI availability report for examples.
REQUIRES_BUILTIN = ("builtin",)              # ships with Windows (notepad, calc, explorer)
REQUIRES_PLAYWRIGHT = ("playwright",)        # Playwright's own browser download
REQUIRES_CHROME = ("app", (r"^Google Chrome$",))
REQUIRES_ANY_BROWSER = ("app", (
    r"^Google Chrome$", r"^Microsoft Edge$", r"^Microsoft\.MicrosoftEdge\.Stable$",
    r"^Mozilla Firefox\b", r"^Brave$", r"^Opera\b",
))


def requires_app(*patterns: str):
    return ("app", tuple(patterns))


class AdapterBase(ABC):
    """
    Minimal adapter interface. Adapters MUST NOT perform destructive actions
    without respecting the dry_run flag and logs.
    """

    # Natural-language names this adapter's platform is known by, e.g.
    # ["whatsapp"]. Matched case-insensitively as a substring of the
    # command text by CommandRouter.
    PLATFORM_ALIASES: List[str] = []
    # None = not declared; AvailabilityChecker then falls back to the old
    # alias-substring check. Every live connector declares one (tested).
    INSTALL_REQUIREMENT: Optional[tuple] = None

    # Actions this adapter supports, declared by subclasses. The base four
    # (open_app/close_app/send_message/read_unread) are required by the
    # abstract methods below; subclasses may declare additional actions
    # here as they gain platform-specific methods beyond the base four.
    ACTIONS: List[ActionSpec] = []

    # None (the default -- true for nearly everything until Phase 2g
    # builds adapters) means no browser fallback is offered when the
    # native app isn't installed.
    BROWSER_EQUIVALENT: Optional[BrowserEquivalent] = None

    # Phase 6 (v3.25): what the action REALLY did, in one sentence JARVIS
    # can say. Set by actions that check their own result (see
    # platform_adapters/verify.py). UIExecutor clears it before each call
    # and speaks it instead of a bare "OK"/"FAILED" when present.
    last_report: str = ""
    last_verified: Optional[bool] = None

    def __init__(self, logger, dry_run: bool = False):
        self.logger = logger
        self.dry_run = dry_run
        self.last_report = ""
        self.last_verified = None

    def report(self, text: str, verified: Optional[bool] = None) -> None:
        """verified: True = seen on screen; False = failed the check;
        None = done but couldn't check. Feeds the audit's outcome."""
        self.last_report = text
        self.last_verified = verified
        self.log_action("report", {"text": text, "verified": verified})

    #: True for connectors that reach other people. They only ever PREPARE a
    #: message: the person picks who gets it and presses Send. "Messages to
    #: other people always ask" (owner decision), and JARVIS can't see for
    #: sure whose chat is open. UIExecutor treats a send_message from such a
    #: connector that isn't a draft as a failure and says so.
    REACHES_PEOPLE: bool = False
    drafted: bool = False

    #: The program files whose windows this connector may act on. A window's
    #: title is not enough (review K1, K2).
    PROGRAMS: tuple = ()
    #: The window's title must be exactly WINDOW_TITLE, nothing more.
    EXACT_TITLE: bool = False

    def close_site_tab(self) -> bool:
        """"Close Google" means that tab. It used to close the whole Chrome
        window, with every other tab in it (review K2). Only the tab in front
        can be seen, so only that one is closed."""
        from . import verify
        site = self.SITE_NAME or self.WINDOW_TITLE
        title = verify.active_title() or ""
        page = verify.page_part(title)
        mine = bool(page) and bool(re.search(self.PAGE_TITLE_PATTERN or re.escape(site), page, re.IGNORECASE))
        if verify.front_process() != "chrome" or not verify.is_browser_title(title) or not mine:
            return self.outcome(f"{site} isn't the tab in front in Chrome, so I didn't close anything.", False)
        if verify.front_process() != "chrome" or verify.active_title() != title:
            return self.outcome("Another window came to the front, so I didn't close anything.", False)
        self.backend.hotkey("ctrl", "w")
        for _ in range(8):
            time.sleep(0.25)
            now = verify.active_title()
            if now is None or now == title:
                continue
            if verify.front_process() == "chrome":
                return self.outcome(f"I closed the {site} tab.", True)
            break  # another program is in front: that proves nothing (review R6)
        return self.outcome(f"I told Chrome to close the {site} tab, but I couldn't see it close.", None)

    def draft_ready(self, text: str) -> bool:
        """The message is prepared, not sent. Never `verified`."""
        self.drafted = True
        self.report(text)
        return True

    def not_drafted(self, text: str) -> bool:
        self.drafted = False
        self.report(text, verified=False)
        return False

    def outcome(self, text: str, verified: Optional[bool]) -> bool:
        """report(), then the action's result: False only if the check failed."""
        self.report(text, verified)
        return verified is not False

    # Page title (browser name removed) each web connector expects in the
    # FOREGROUND window once its page has loaded.
    PAGE_TITLE_PATTERN: str = ""
    SITE_NAME: str = ""
    #: The page this site shows to someone who isn't signed in.
    SIGNED_OUT_TITLE: str = ""

    def open_url_verified(self, url: str, expect: str = "") -> bool:
        """Open `url` in Chrome and confirm the expected page is in the
        foreground window (live-run D36/D37, review F1/F4). Nothing is ever
        typed: the URL goes to Chrome as a plain argument. Returns False
        only when the check ran and the page is not there."""
        from . import verify
        from AgentCore import stays_here
        if not self.REACHES_PEOPLE:  # a mail to a person is not the gate's business
            # A second net under for_the_web, for a connector that forgets it. Long numbers are the page's own.
            to = urllib.parse.urlsplit(url)
            stays_here.check(re.sub(r"\d{6,}|[/&=?_-]", " ", urllib.parse.unquote_plus(f"{to.path} {to.query}")), stays_here.SAID)
        # The host only: an address can hold a post or a search (review W6).
        self.log_action("navigate", {"site": urllib.parse.urlsplit(url).hostname, "dry_run": self.dry_run})
        if self.dry_run:
            return True
        backend = getattr(self, "backend", None)
        site = self.SITE_NAME or "the page"
        before = verify.page_part(verify.active_title() or "")
        opener = getattr(backend, "open_url_in_chrome", None)
        if opener is None or not opener(url):
            self.report(f"I couldn't start Chrome to open {site}.", verified=False)
            return False
        pattern = expect or self.PAGE_TITLE_PATTERN
        if not pattern:
            self.report(f"I opened {site}, but I couldn't check that it loaded.")
            return True
        title = verify.wait_for_active_page(pattern, timeout=20, exclude=before or None, browser_only=True)
        if title is None:
            self.report(f"I opened {site}, but I couldn't read the screen to check it loaded.")
            return True
        if not title:
            titles = verify.window_titles() or []
            rx = re.compile(pattern, re.IGNORECASE)
            current = verify.page_part(verify.active_title() or "")
            if before and current == before and rx.search(before):
                # Review M2: same page as before; can't tell it reloaded.
                self.report(f"{site} is showing {before[:80]}, the same as before, so I couldn't confirm it loaded again.")
                return True
            if any(verify.is_browser_title(t) and rx.search(verify.page_part(t) or "")
                   and verify.page_part(t) != before for t in titles):
                # Review M1: it opened, just not in front -- not a failure.
                self.report(f"I opened {site}, but it isn't the window in front, so I couldn't check it.")
                return True
            active = verify.active_title() or ""
            general = re.compile(self.PAGE_TITLE_PATTERN, re.IGNORECASE) if self.PAGE_TITLE_PATTERN else None
            if (general and verify.is_browser_title(active) and verify.page_part(active) != before
                    and general.search(verify.page_part(active))):
                # Re-review: the site opened but shows something slightly
                # different (e.g. Google rewrote the query): can't confirm,
                # but not a failure either.
                self.report(f"{site} opened, showing {verify.page_part(active)[:80]}, which isn't exactly what "
                            f"I expected, so I couldn't confirm it.")
                return True
            if self.SIGNED_OUT_TITLE and verify.is_browser_title(active) and re.search(
                    self.SIGNED_OUT_TITLE, verify.page_part(active), re.IGNORECASE):
                self.report(f"{site} is open, but you're not signed in there. Sign in once in Chrome, then ask me again.")
                return True
            if any(verify.CHROME_SETUP.search(verify.page_part(t) or t) for t in titles):
                self.report(f"I couldn't open {site}: Chrome is showing its first-time setup screen. "
                            f"Finish or close that once, then ask me again.", verified=False)
            else:
                self.report(f"I tried to open {site}, but it didn't appear within 20 seconds.", verified=False)
            return False
        self.report(f"{site} is open: {title[:80]}.", verified=True)
        return True

    @classmethod
    def supports(cls, action_name: str) -> bool:
        return any(spec.name == action_name for spec in cls.ACTIONS)

    @abstractmethod
    def open_app(self) -> bool:
        """Open the target app/window. Return True on success."""
        raise NotImplementedError

    @abstractmethod
    def close_app(self) -> bool:
        """Close the target app/window gracefully."""
        raise NotImplementedError

    def close_checked(self, name: str, wait: float = 5.0) -> bool:
        """Close the app's window, then look. A save prompt leaves it open:
        that is not "closed" (live check, 22 Dec)."""
        import time as _t
        from platform_adapters import verify

        def open_now():
            """The app's own windows. A save prompt is titled plain "Notepad";
            when a document window is there, only that one counts."""
            titles = verify.window_titles()
            if titles is None:
                return None
            docs = [t for t in titles if t.endswith(f"- {self.WINDOW_TITLE}")]
            return docs or [t for t in titles if t == self.WINDOW_TITLE]
        state = self.dialog_state(name)
        if state is None and sys.platform.startswith("win"):
            return self.outcome(f"I can't see whether {name} is asking something, so I left it open.", False)
        if state:
            return self.outcome(f"{name} has a question open, maybe about saving. Please answer it, "
                                "then ask me again.", False)
        before = open_now()
        if not self.backend.close_window(self.WINDOW_TITLE, programs=self.PROGRAMS, exact=self.EXACT_TITLE):
            return self.outcome(f"{name} is open, but another window won't let it come to the front, so I didn't "
                                f"close it." if before else f"I couldn't find {name} to close it.", False)
        if not before:
            return self.outcome(f"I told {name} to close, but I couldn't check it.", None)
        end = _t.time() + wait
        while True:
            now = open_now()
            if now is not None and len(now) < len(before):
                state = self.dialog_state(name)
                if state is False or (state is None and not sys.platform.startswith("win")):
                    return self.outcome(f"{name} is closed.", True)
            if _t.time() >= end:
                return self.outcome(f"{name} is still open. It may be asking whether to save.", False)
            _t.sleep(0.3)

    @staticmethod
    def dialog_state(name: str) -> Optional[bool]:
        """Any dialog up in any window of the app (review F1). None: can't tell."""
        from platform_adapters import any_app
        return any_app.dialog_open(name)

    def asking_to_save(self, name: str) -> bool:
        """On Windows "can't tell" counts as yes: keys would answer the
        question (review N4)."""
        state = self.dialog_state(name)
        return state is True or (state is None and sys.platform.startswith("win"))

    @abstractmethod
    def send_message(self, target: str, message: str) -> bool:
        """Send a message to target (username/number/channel)."""
        raise NotImplementedError

    @abstractmethod
    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Return recent messages as list of dicts {id, from, text, timestamp}"""
        raise NotImplementedError

    def log_action(self, action: str, meta: Dict[str, Any] = None) -> None:
        self.logger.info({"action": action, "meta": meta, "ts": time.time()})
