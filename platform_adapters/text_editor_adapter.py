from __future__ import annotations

import re
import sys
import time
from typing import Any, Dict, List

from .adapter_base import ActionSpec, AdapterBase, REQUIRES_BUILTIN
from .gui_backend import GUIBackend


class TextEditorAdapter(AdapterBase):
    WINDOW_TITLE = "Notepad"
    PROGRAMS = ('notepad.exe',)
    PLATFORM_ALIASES = ["notepad", "text editor", "editor"]
    INSTALL_REQUIREMENT = REQUIRES_BUILTIN
    ACTIONS = [
        ActionSpec("open_app", verbs=["open", "launch", "start"]),
        ActionSpec("close_app", verbs=["close", "quit", "exit"]),
        ActionSpec("send_message", verbs=["type", "write", "note"], requires_message=True),
        ActionSpec("read_unread", verbs=["read"]),
        ActionSpec("save_file", verbs=["save"], requires_target=True),
    ]

    def __init__(self, logger, dry_run: bool = False, backend: GUIBackend = None):
        super().__init__(logger=logger, dry_run=dry_run)
        self.backend = backend or GUIBackend()

    def open_app(self) -> bool:
        self.log_action("open_app", {"target": "text_editor", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        if self.backend.activate_window(self.WINDOW_TITLE, programs=self.PROGRAMS):
            self.report("Notepad is open.", verified=True)
            return True
        if sys.platform.startswith("win"):
            from . import verify
            self.backend.open_command("start notepad")
            seen = verify.wait_for_title(r"Notepad$", timeout=20)
            if seen is None:
                self.report("I opened Notepad, but couldn't check the screen.")
                return True
            if seen:
                self.report("Notepad is open.", verified=True)
                return True
            self.report("I tried to open Notepad, but it didn't appear.", verified=False)
            return False
        if os_is_mac():
            return self.backend.open_command("open -a TextEdit")
        if sys.platform.startswith("linux"):
            return self.backend.open_command("gedit")
        return self.backend.open_command("start notepad")

    def close_app(self) -> bool:
        self.log_action("close_app", {"target": "text_editor", "dry_run": self.dry_run})
        if self.dry_run:
            return True
        return self.close_checked("Notepad")

    def send_message(self, target: str, message: str) -> bool:
        self.log_action("send_message_start", {"characters": len(message or ""), "dry_run": self.dry_run})
        if self.dry_run:
            return True
        message = re.sub(r"[\r\n]+", " ", message or "").strip()
        if not message:
            return self.outcome("I didn't catch what to type.", False)
        if not sys.platform.startswith("win"):
            return self.outcome("I can only type into Notepad on Windows, so I didn't type anything.", False)
        from . import notepad_box, verify
        # Look before opening: opening brings one Notepad to the front, and with
        # two open the note went into that one without a question (review N1).
        box, problem = notepad_box.find()
        if problem == notepad_box.NOT_RUNNING:
            self.open_app()
            if verify.wait_for_title(r"Notepad$", timeout=20) == "":
                return self.outcome("Notepad didn't open, so I didn't type anything.", False)
            box, problem = notepad_box.find()
        for _ in range(20):  # the text box comes a moment after the window (live run 51253274571)
            if box or problem not in (notepad_box.NOT_RUNNING, notepad_box.NO_ONE_BOX):
                break
            time.sleep(0.25)
            box, problem = notepad_box.find()
        if box and not notepad_box.is_in_front(box):
            # So the person sees it. Never open_app(): it could start a second, empty Notepad.
            self.backend.activate_window(self.WINDOW_TITLE, programs=self.PROGRAMS)
        if self.asking_to_save("Notepad"):  # also True when Windows won't say
            return self.outcome("Notepad may be asking whether to save, so I didn't type anything.", False)
        before = notepad_box.read(box) if box else None
        if before is None:
            return self.outcome(f"{problem or 'I could not read the note.'} I didn't type anything.", False)
        # On its own line: Windows 11's Notepad reopens yesterday's note.
        start = "" if not before or before.endswith(("\r", "\n")) else "\r\n"
        name = notepad_box.note_name(box)
        taken = notepad_box.add_at_end(box, f"{start}{message}\r\n")
        want, old = verify.normalize_space(message), verify.normalize_space(before)
        for _ in range(7):
            after = notepad_box.read(box)
            now = verify.normalize_space(after or "")
            if after is not None and now == f"{old} {want}".strip():
                # Say which note: the wrong patient's note is the mistake to catch (review N2).
                where = f"Typed in {name or 'Notepad'}" if not old else \
                    f"Added to the note {name}, which already had text" if name else "Added to the unsaved note that was already open"
                return self.outcome(f"{where}: {message}", True)
            time.sleep(0.4)
        if after is None or not taken:  # it may still take the text late (review N3)
            return self.outcome("Notepad is slow to answer, so I can't tell whether your text went in. Please look before "
                                "saying it again.", None)
        return self.outcome("I tried to type it, but Notepad doesn't show it as you said it. Please check the note.", False)

    @staticmethod
    def reason_to_ask() -> str:
        """For auto mode, just before typing: "" only if an open, empty note was seen.
        Windows 11's Notepad brings back its old notes, perhaps another patient's."""
        from . import notepad_box
        box, _ = notepad_box.find()
        for _ in range(12):  # just opened: the box comes a moment later
            if box:
                break
            time.sleep(0.25)
            box, _ = notepad_box.find()
        text = notepad_box.read(box) if box else None
        if text is None:
            return "I can't see an empty note, so this may go into one that already has text."
        name = notepad_box.note_name(box)
        return f"The note{' ' + name if name else ''} already has text, and this would be added to it." if text.strip() else ""

    @staticmethod
    def _in_text() -> bool:
        from platform_adapters import any_app
        return any_app.typing_in_text("notepad")

    def read_unread(self, limit: int = 10) -> List[Dict[str, Any]]:
        self.log_action("read_unread", {"limit": limit, "dry_run": self.dry_run})
        if self.dry_run:
            return []
        text = self.backend.read_visible_text().strip()
        if not text:
            return []
        return [{"id": "editor-0", "from": "editor", "text": text[:500], "timestamp": time.time()}]

    def save_file(self, target: str = "", message: str = "") -> bool:
        """Ported from AgentCore/platform_adapters/notepad (audit
        class-b): the original had hardcoded, explicitly-admitted-guessed
        click coordinates ("# Guess" comments) for the File/Save menu and
        Save button. Ctrl+S is Notepad's real, reliable save shortcut --
        no coordinate-based clicking needed at all, which is a more
        robust fix than routing through UIScanner for a fixed-shortcut
        action. save_file declares requires_target=True (matches the
        established "save notepad to X" phrasing, same "to"-marker
        pattern as send_message elsewhere); if no real filename was
        given, target falls back to the platform alias itself
        ("notepad") -- filtered out below as "no filename provided"
        rather than saved as a literal filename."""
        target = " ".join(target.split())  # a line break is an Enter key (review F1)
        filename = target if target.lower() not in (a.lower() for a in self.PLATFORM_ALIASES) else ""
        self.log_action("save_file", {"filename": filename, "dry_run": self.dry_run})
        if not filename:
            return False
        if self.dry_run:
            return True
        if not sys.platform.startswith("win"):
            return self.outcome("I can only save Notepad files on Windows.", False)
        # Review N5: this pressed Ctrl+S in whatever was in front, then typed
        # the file name and Enter. For a note that already had a file there is
        # no Save As box, so the name went into the note itself.
        from . import any_app, verify
        if not filename.isascii():
            return self.outcome("I can't type that file name yet, so I didn't save anything.", False)
        if not self.backend.activate_window(self.WINDOW_TITLE, programs=self.PROGRAMS) or self.asking_to_save("Notepad") or not self._in_text():
            return self.outcome("I couldn't get to Notepad's text, or it has a question open, so I didn't save "
                                "anything.", False)
        before = {t.lower() for t in verify.window_titles() or []}
        self.backend.hotkey("ctrl", "s")
        end = time.time() + 4
        while any_app.dialog_open("Notepad") is not True:
            if time.time() >= end:
                return self.outcome(f"I pressed save. Notepad didn't ask for a name, so this note may already have "
                                    f"one. I didn't use '{filename}'.", None)
            time.sleep(0.3)
        time.sleep(0.3)
        if not self._in_text():
            return self.outcome("Notepad is asking for a name, but I can't see its name box. Please type it "
                                "yourself.", False)
        self.backend.type_text(filename)
        if not self._in_text():
            return self.outcome("Something else came to the front while I was typing the file name, so I stopped. "
                                "I didn't press Save.", False)
        self.backend.press("enter")
        names = {f"{n} - notepad" for n in (filename.lower(), filename.rsplit(".", 1)[0].lower(),
                                            f"{filename.lower()}.txt")}
        end = time.time() + 5
        while time.time() < end:
            titles = verify.window_titles() or []
            if any_app.dialog_open("Notepad") is False and any(
                    t.lower() in names for t in titles):
                if names & before:  # that name was on screen already: proves nothing (review F5)
                    return self.outcome(f"I pressed Save for {filename}, but a note with that name was already open, "
                                        "so I can't tell if it worked.", None)
                return self.outcome(f"Saved as {filename}.", True)
            time.sleep(0.3)
        return self.outcome(f"I typed the name {filename}, but I can't see that it was saved. Notepad may be asking "
                            "something, like replacing a file.", False)


def os_is_mac() -> bool:
    return sys.platform == "darwin"
