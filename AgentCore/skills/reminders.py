"""
Reminders and alarms (ported from Time_Operations/, v3.24). Local only.

Old behaviour it replaces: two threads polled schedule.txt / Alam_data.txt
once a minute and matched "07:30PM" strings, with the reminder text stored
as "Sir tis is Your ... time". Now: one JSON store, real datetimes (so a
time already past today means tomorrow), relative times ("in 10 minutes"),
and a scheduler that speaks each due item once.

Store: JARVIS_REMINDERS_PATH, else state/reminders.json in the project.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .base import Skill, SkillResult, audit_skill

_DEFAULT_PATH = Path(__file__).resolve().parents[2] / "state" / "reminders.json"

_TIME = r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ampm>a\.?m\.?|p\.?m\.?)?"
_REL = r"in\s+(?P<n>\d+)\s*(?P<unit>minutes?|mins?|hours?|hrs?)"


def store_path() -> Path:
    return Path(os.environ.get("JARVIS_REMINDERS_PATH") or _DEFAULT_PATH)


def parse_when(text: str, now: datetime) -> Optional[datetime]:
    """'at 7:30 pm', 'at 7 pm', 'at 19:30', 'for 6 am', 'in 10 minutes'."""
    rel = re.search(_REL, text, re.IGNORECASE)
    if rel:
        n = int(rel.group("n"))
        unit = rel.group("unit").lower()
        return now + (timedelta(hours=n) if unit.startswith("h") else timedelta(minutes=n))
    m = re.search(r"\b(?:at|for)\s+" + _TIME + r"\b", text, re.IGNORECASE)
    if not m:
        return None
    h, mi = int(m.group("h")), int(m.group("m") or 0)
    ampm = (m.group("ampm") or "").replace(".", "").lower()
    if ampm:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ampm == "pm" else 0)
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    if not ampm and 1 <= h <= 12:
        # "at 7" / "at 7:30" with no am/pm is ambiguous; ask rather than guess.
        return None
    when = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if when <= now:
        when += timedelta(days=1)
    return when


class ReminderStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else store_path()
        self._lock = threading.Lock()

    def load(self) -> List[Dict]:
        try:
            return json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _save(self, items: List[Dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, indent=2), encoding="utf-8")
        os.replace(tmp, self.path)

    def add(self, kind: str, when: datetime, text: str) -> Dict:
        item = {"id": uuid.uuid4().hex[:8], "kind": kind, "when": when.isoformat(timespec="minutes"),
                "text": text, "done": False}
        with self._lock:
            items = self.load()
            items.append(item)
            self._save(items)
        return item

    def pending(self) -> List[Dict]:
        return sorted((i for i in self.load() if not i.get("done")), key=lambda i: i["when"])

    def clear(self) -> int:
        with self._lock:
            items = self.load()
            n = sum(1 for i in items if not i.get("done"))
            self._save([i for i in items if i.get("done")])
        return n

    def take_due(self, now: datetime) -> List[Dict]:
        """Mark and return every pending item whose time has come."""
        with self._lock:
            items = self.load()
            due = [i for i in items if not i.get("done") and datetime.fromisoformat(i["when"]) <= now]
            for i in due:
                i["done"] = True
            if due:
                self._save(items)
        return due


def _say_time(dt: datetime, now: datetime) -> str:
    day = "today" if dt.date() == now.date() else "tomorrow" if dt.date() == (now + timedelta(days=1)).date() else dt.strftime("%A %d %B")
    return f"{dt.strftime('%I:%M %p').lstrip('0')} {day}"


def make_skills(store: Optional[ReminderStore] = None, clock: Callable[[], datetime] = datetime.now) -> List[Skill]:
    store = store or ReminderStore()

    def set_reminder(m, text):
        now = clock()
        when = parse_when(text, now)
        what = (m.group("what") or "").strip(" .,")
        what = re.sub(r"\s*\b(?:at|for)\s+" + _TIME + r"\b", "", what, flags=re.IGNORECASE)
        what = re.sub(r"\s*" + _REL, "", what, flags=re.IGNORECASE).strip(" .,")
        if when is None:
            return SkillResult("When should I remind you? Say a time like 7:30 pm, or in 10 minutes.", ok=False)
        if not what:
            return SkillResult("What should I remind you about?", ok=False)
        store.add("reminder", when, what)
        warn = audit_skill("reminders", "add_reminder", what, text, True)
        return SkillResult(f"Okay, I'll remind you to {what} at {_say_time(when, now)}.", audit_warning=warn)

    def set_alarm(m, text):
        now = clock()
        when = parse_when(text, now)
        if when is None:
            return SkillResult("What time should the alarm be? For example: set an alarm for 6:30 am.", ok=False)
        store.add("alarm", when, "alarm")
        warn = audit_skill("reminders", "add_alarm", when.isoformat(timespec="minutes"), text, True)
        return SkillResult(f"Alarm set for {_say_time(when, now)}.", audit_warning=warn)

    def list_items(m, text):
        items = store.pending()
        if not items:
            return SkillResult("You have no reminders or alarms.")
        now = clock()
        parts = [f"{'alarm' if i['kind'] == 'alarm' else i['text']} at {_say_time(datetime.fromisoformat(i['when']), now)}"
                 for i in items[:5]]
        more = f", and {len(items) - 5} more" if len(items) > 5 else ""
        return SkillResult("You have: " + "; ".join(parts) + more + ".")

    def clear_items(m, text):
        n = store.clear()
        warn = audit_skill("reminders", "clear_all", str(n), text, True)
        return SkillResult(f"Cleared {n} reminder{'s' if n != 1 else ''} and alarms." if n else "There was nothing to clear.",
                           audit_warning=warn)

    return [
        Skill("reminders", [r"^remind me (?:to )?(?P<what>.+)$"], set_reminder, changes_state=True),
        Skill("alarm", [r"^(?:set|create) (?:an |the )?alarm\b(?P<what>.*)$", r"^wake me (?:up )?(?P<what>.+)$"],
              set_alarm, changes_state=True),
        Skill("list_reminders", [r"^(?:what are |list |show |tell me )?(?:my )?(?:reminders|alarms)\??$",
                                 r"^(?:do i have any )(?:reminders|alarms)\??$"], list_items),
        Skill("clear_reminders", [r"^(?:clear|cancel|delete) (?:all )?(?:my )?(?:reminders|alarms)(?: and alarms)?$"],
              clear_items, changes_state=True),
    ]


class ReminderScheduler:
    """Speaks due reminders. Runs as a daemon thread inside the wake service."""

    def __init__(self, speak_fn: Callable[[str], None], store: Optional[ReminderStore] = None,
                 interval_s: float = 15.0, clock: Callable[[], datetime] = datetime.now):
        self._speak = speak_fn
        self._store = store or ReminderStore()
        self._interval = interval_s
        self._clock = clock
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def tick(self) -> List[Dict]:
        due = self._store.take_due(self._clock())
        for item in due:
            self._speak("Alarm! It's time." if item["kind"] == "alarm" else f"Reminder: {item['text']}.")
        return due

    def _run(self):
        while not self._stop.wait(self._interval):
            try:
                self.tick()
            except Exception as e:
                print(f"[Reminders] tick failed: {e}")

    def start(self):
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="ReminderScheduler", daemon=True)
            self._thread.start()

    def stop(self):
        self._stop.set()
