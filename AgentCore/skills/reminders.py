"""
Reminders and alarms (ported from Time_Operations/, v3.24). Local only.

Old behaviour it replaces: two threads polled schedule.txt / Alam_data.txt
once a minute and matched "07:30PM" strings, with the reminder text stored
as "Sir tis is Your ... time". Now: one JSON store, real datetimes (so a
time already past today means tomorrow), relative times ("in 10 minutes"),
and a scheduler that announces each due item once (voice + Windows toast).

Store: JARVIS_REMINDERS_PATH, else state/reminders.json in the project.

Parsing rules (v3.24 review F2/F4):
- The time is taken only from the START ("remind me at 7 pm to X",
  "remind me in an hour to X") or the END ("remind me to X at 7 pm"), so
  numbers inside the reminder ("prepare for 2 admissions") are left alone.
- A time at both ends ("at 8 pm to check bed 4 in 2 hours") is ambiguous:
  JARVIS asks instead of picking one.
- Clock times use "at"; "for" is only accepted for alarms.
- The reminder is stored in the user's own words (numbers not rewritten).
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import threading
import uuid
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .base import Skill, SkillResult, audit_skill
from .spoken import normalize

_DEFAULT_PATH = Path(__file__).resolve().parents[2] / "state" / "reminders.json"

_TIME = r"(?P<h>\d{1,2})(?::(?P<m>\d{2}))?\s*(?P<ampm>am|pm)?"
_REL = r"in\s+(?P<n>\d+|an?)\s*(?P<unit>minutes?|mins?|hours?|hrs?)"

# A time phrase as the user said it, digits or number words (pre-normalisation).
_NUMW = (r"(?:\d{1,2}(?::\d{2})?|zero|oh|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|"
         r"thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty)")
_SAID_CLOCK = rf"at\s+{_NUMW}(?:[\s-]+{_NUMW}){{0,2}}(?:\s*o'?\s*clock)?(?:\s*[ap]\s*\.?\s*m\b\.?)?"
_SAID_REL = rf"in\s+(?:an?|{_NUMW}(?:[\s-]+{_NUMW})?)\s+(?:minutes?|mins?|hours?|hrs?)"
_SAID_WHEN = rf"(?:{_SAID_CLOCK}|{_SAID_REL})"
_LEAD_RE = re.compile(rf"^(?P<when>{_SAID_WHEN})(?:\s+|$)(?P<rest>.*)$", re.IGNORECASE)
_TRAIL_RE = re.compile(rf"^(?P<rest>.*?)(?:^|\s+)(?P<when>{_SAID_WHEN})[\s.?!]*$", re.IGNORECASE)

# One lock per store file, shared by every ReminderStore on that file (F1):
# the router's skills and the scheduler used to hold separate locks on the
# same file and lost each other's writes.
_PATH_LOCKS: Dict[str, threading.Lock] = {}
_PATH_LOCKS_GUARD = threading.Lock()


def _lock_for(path: Path) -> threading.Lock:
    key = str(Path(path).resolve())
    with _PATH_LOCKS_GUARD:
        return _PATH_LOCKS.setdefault(key, threading.Lock())


def store_path() -> Path:
    return Path(os.environ.get("JARVIS_REMINDERS_PATH") or _DEFAULT_PATH)


def parse_when(text: str, now: datetime, allow_for: bool = False) -> Optional[datetime]:
    """Parse ONE normalised time phrase: 'at 7:30 pm', 'at 19:30',
    'in 10 minutes', 'in an hour' (and 'for 6 am' if allow_for)."""
    rel = re.search(_REL, text, re.IGNORECASE)
    if rel:
        n = rel.group("n").lower()
        n = 1 if n in ("a", "an") else int(n)
        unit = rel.group("unit").lower()
        return now + (timedelta(hours=n) if unit.startswith("h") else timedelta(minutes=n))
    prep = r"(?:at|for)" if allow_for else r"at"
    m = re.search(rf"\b{prep}\s+" + _TIME + r"\b", text, re.IGNORECASE)
    if not m:
        return None
    h, mi = int(m.group("h")), int(m.group("m") or 0)
    ampm = (m.group("ampm") or "").lower()
    if ampm:
        if not 1 <= h <= 12:
            return None
        h = h % 12 + (12 if ampm == "pm" else 0)
    elif 1 <= h <= 12:
        # "at 7" / "at 7:30" with no am/pm is ambiguous; ask rather than guess.
        return None
    if not (0 <= h <= 23 and 0 <= mi <= 59):
        return None
    when = now.replace(hour=h, minute=mi, second=0, microsecond=0)
    if when <= now:
        when += timedelta(days=1)
    return when


def split_reminder(said: str):
    """'call ward at seven p m' -> ('call ward', 'at seven p m', None).
    Returns (what, when_phrase, problem). `said` is everything after
    'remind me', in the user's own words."""
    body = said.strip(" .?!,")
    lead = _LEAD_RE.match(body)
    lead_when, rest = (lead.group("when"), lead.group("rest")) if lead else (None, body)
    trail = _TRAIL_RE.match(rest)
    trail_when = trail.group("when") if trail else None
    if lead_when and trail_when:
        return None, None, "two_times"
    if trail_when:
        rest = trail.group("rest")
    when = lead_when or trail_when
    what = re.sub(r"^(?:to|that|about)\s+", "", rest.strip(" .?!,"), flags=re.IGNORECASE).strip(" .,")
    if when is None:
        return what, None, "no_time"
    return what, when, None


class ReminderStore:
    def __init__(self, path: Optional[Path] = None):
        self.path = Path(path) if path else store_path()
        self._lock = _lock_for(self.path)

    def load(self) -> List[Dict]:
        """[] if there is no file yet. A file that can't be read as a list
        is renamed aside (never silently overwritten) and [] returned."""
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return []
        try:
            data = json.loads(raw)
            if not isinstance(data, list):
                raise ValueError("not a list")
            return data
        except ValueError:
            bad = self.path.with_name(f"{self.path.stem}.corrupt-{datetime.now():%Y%m%d-%H%M%S}{self.path.suffix}")
            try:
                os.replace(self.path, bad)
                print(f"[Reminders] {self.path.name} was unreadable; kept it as {bad.name}")
            except OSError:
                pass
            return []

    def _save(self, items: List[Dict]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=self.path.stem + ".", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(items, f, indent=2)
            os.replace(tmp, self.path)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise

    def add(self, kind: str, when: datetime, text: str) -> Dict:
        item = {"id": uuid.uuid4().hex[:8], "kind": kind, "when": when.isoformat(timespec="minutes"),
                "text": text, "done": False}
        with self._lock:
            items = self.load()
            items.append(item)
            self._save(items)
        return item

    def pending(self) -> List[Dict]:
        with self._lock:
            items = self.load()
        return sorted((i for i in items if not i.get("done")), key=lambda i: i["when"])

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
    d = (dt.date() - now.date()).days
    day = {0: "today", 1: "tomorrow", -1: "yesterday"}.get(d, dt.strftime("%A %d %B"))
    return f"{dt.strftime('%I:%M %p').lstrip('0')} {day}"


def make_skills(store: Optional[ReminderStore] = None, clock: Callable[[], datetime] = datetime.now) -> List[Skill]:
    store = store or ReminderStore()

    def set_reminder(m, text):
        now = clock()
        said = re.sub(r"^\s*remind\s+me\s*", "", text, flags=re.IGNORECASE)
        what, when_phrase, problem = split_reminder(said)
        if problem == "two_times":
            return SkillResult("I heard two times in that. Say it again with just one time.", ok=False)
        if problem == "no_time":
            return SkillResult("When should I remind you? Say a time like 7:30 pm, or in 10 minutes.", ok=False)
        when = parse_when(normalize(when_phrase), now)
        if when is None:
            return SkillResult("I need a clear time, with am or pm, like 7:30 pm, or in 10 minutes.", ok=False)
        if not what:
            return SkillResult("What should I remind you about?", ok=False)
        store.add("reminder", when, what)
        warn = audit_skill("reminders", "add_reminder", what, text, True)
        return SkillResult(f"Okay, I'll remind you to {what} at {_say_time(when, now)}.", audit_warning=warn)

    def set_alarm(m, text):
        now = clock()
        when = parse_when(normalize(text), now, allow_for=True)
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
        Skill("reminders", [r"^remind me\b(?P<what>.+)$"], set_reminder, changes_state=True),
        Skill("alarm", [r"^(?:set|create) (?:an |the )?alarm\b(?P<what>.*)$", r"^wake me (?:up )?(?P<what>.+)$"],
              set_alarm, changes_state=True),
        Skill("list_reminders", [r"^(?:what are |list |show |tell me )?(?:my )?(?:reminders|alarms)\??$",
                                 r"^(?:do i have any )(?:reminders|alarms)\??$"], list_items),
        Skill("clear_reminders", [r"^(?:clear|cancel|delete) (?:all )?(?:my )?(?:reminders|alarms)(?: and alarms)?$"],
              clear_items, changes_state=True),
    ]


class ReminderScheduler:
    """Announces due reminders: voice and, on Windows, a toast notification
    (so a muted or unattended PC still shows them -- review F7).

    `can_speak` gates the voice (review F5): the wake service passes "only
    while asleep", so a reminder never talks over a reply or gets heard as
    a command. Due items wait until then; the toast is shown at once.
    Items that came due while JARVIS was off are announced as missed."""

    LATE_AFTER = timedelta(minutes=2)

    def __init__(self, speak_fn: Callable[[str], None], store: Optional[ReminderStore] = None,
                 interval_s: float = 15.0, clock: Callable[[], datetime] = datetime.now,
                 can_speak: Callable[[], bool] = lambda: True,
                 notify_fn: Optional[Callable[[str], None]] = None,
                 max_hold_s: float = 300.0):
        self._speak = speak_fn
        self._store = store or ReminderStore()
        self._interval = interval_s
        self._clock = clock
        self._can_speak = can_speak
        self._notify = notify_fn
        # Review R1: if JARVIS never gets back to sleep (seen live: a false
        # wake-up kept it in a conversation), a due reminder must not wait
        # forever. After max_hold_s it is spoken anyway.
        self._max_hold = timedelta(seconds=max_hold_s)
        # Due, toast shown, voice not yet given. In memory only: if JARVIS
        # exits first, the voice is lost (the toast was shown) -- review C2.
        self._waiting: List[Dict] = []
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _message(self, item: Dict, now: datetime) -> str:
        when = datetime.fromisoformat(item["when"])
        alarm = item["kind"] == "alarm"
        if now - when > self.LATE_AFTER:
            return (f"Missed {'alarm' if alarm else 'reminder'} from {_say_time(when, now)}"
                    + ("." if alarm else f": {item['text']}."))
        return "Alarm! It's time." if alarm else f"Reminder: {item['text']}."

    def tick(self) -> List[Dict]:
        """Returns the items announced by voice in this tick."""
        now = self._clock()
        for item in self._store.take_due(now):
            if self._notify:
                try:
                    self._notify(self._message(item, now))
                except Exception as e:
                    print(f"[Reminders] notification failed: {e}")
            item["_due_seen"] = now
            self._waiting.append(item)
        spoken = []
        # Review C1: check before EACH item (the user may say "Jarvis"
        # mid-batch) and word it at speaking time, so one held back by a
        # long conversation is announced as missed, not as just now.
        while self._waiting and (self._can_speak() or self._clock() - self._waiting[0]["_due_seen"] >= self._max_hold):
            item = self._waiting.pop(0)
            msg = self._message(item, self._clock())
            print(f"[Reminders] Speaking: {msg}", flush=True)   # D40: provable from the log
            self._speak(msg)
            spoken.append(item)
        return spoken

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
