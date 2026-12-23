"""Opening apps by itself at a set time (blueprint, Phase 3c): "open WhatsApp every
day at 9 am".

The owner's rule (channel row 15): alone, JARVIS may only open, navigate and read.
So only opening can be scheduled; anything else is refused when it is asked for,
not at 9 o'clock. What was understood when it was asked is what runs: the words
are not read again. It runs through the same checks as a spoken order, and only
while nobody is talking to JARVIS. If the PC was off, it is not done late; JARVIS
says so. "What is scheduled" lists it all, "cancel ..." removes it.
"""
from __future__ import annotations

import json
import os
import re
import threading
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Dict, List, Optional

from .base import Skill, SkillResult, audit_skill
from .reminders import _SAID_WHEN, _say_time, parse_when
from .spoken import normalize

_DAYS = r"(?P<{0}>every ?day|daily|every weekday|on weekdays|every (?:mon|tues|wednes|thurs|fri|satur|sun)day|today|tomorrow)"
_OPEN = (rf"^(?!.*\b(?:and|then)\b)(?:please )?(?:open|launch|start) (?:the |my )?(?P<app>[\w .-]+?)(?: {_DAYS.format('d1')})? (?P<when>{_SAID_WHEN})(?: {_DAYS.format('d2')})?[.!]?$")
#: Not when the words may belong to a note or a message: "type in notepad take one
#: tablet every day" is a note, "message mom saying come every day" a message.
_OTHER = (rf"^(?!.*\b(?:notepad|note pad|editor|note|saying|says|that)\b)(?:please )?(?:close|quit|type|write|send|message|play|press|click|save|read|search|post|email|delete|run)\b.+? {_DAYS.format('d1')}(?: {_SAID_WHEN})?[.!]?$")
LATE = timedelta(minutes=10)
_lock = threading.Lock()


def _file() -> Path:
    return Path(os.environ.get("JARVIS_SCHEDULE_PATH") or Path(__file__).resolve().parents[2] / "state" / "schedule.json")


def load() -> List[Dict]:
    try:
        items = json.loads(_file().read_text(encoding="utf-8"))
        good = [i for i in items if isinstance(i, dict) and all(isinstance(i.get(k), str) for k in ("app", "adapter", "next", "days")) and datetime.fromisoformat(i["next"])]
        return good if isinstance(items, list) else []
    except FileNotFoundError:
        return []
    except (OSError, ValueError, TypeError) as e:
        print(f"[Schedule] can't be read: {type(e).__name__}. Nothing scheduled will run.")
        return []


def _save(items: List[Dict]) -> None:
    f = _file()
    f.parent.mkdir(parents=True, exist_ok=True)
    new = f.with_suffix(".new")
    new.write_text(json.dumps(items, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(new, f)


def _days(said: str) -> str:
    said = said.lower().replace(" ", "")
    return "" if said in ("", "today", "tomorrow") else "daily" if said in ("everyday", "daily") else "weekdays" if "weekday" in said else said[5:8]  # "mon"


def _fits(when: datetime, days: str) -> bool:
    return days in ("", "daily") or (when.weekday() < 5 if days == "weekdays" else when.strftime("%a").lower() == days)


def _next(when: datetime, days: str) -> datetime:
    while not _fits(when, days):
        when += timedelta(days=1)
    return when


def _in_words(i: Dict, now: datetime) -> str:
    when = datetime.fromisoformat(i["next"])
    often = {"": "", "daily": "every day", "weekdays": "on weekdays"}.get(i["days"], f"every {when.strftime('%A')}")
    return f"open {i['app']} {often} at {when.strftime('%I:%M %p').lstrip('0')}" if often else f"open {i['app']} at {_say_time(when, now)}"


def take_due(now: datetime) -> List[Dict]:
    """What must be opened now. Each time is used once, also after a crash. An item
    that is too late comes back with "late": it is not to be done."""
    with _lock:
        items, due, keep = load(), [], []
        for i in items:
            when = datetime.fromisoformat(i["next"])
            if when > now:
                keep.append(i)
                continue
            due.append({**i, "late": now - when > LATE})
            if i["days"]:
                following = when
                while following <= now:
                    following = _next(following + timedelta(days=1), i["days"])
                keep.append({**i, "next": following.isoformat(timespec="minutes")})
        if due:
            _save(keep)
        return due


def make_skills(clock: Callable[[], datetime] = datetime.now, understand: Optional[Callable] = None) -> List[Skill]:
    if understand is None:
        def understand(words):
            from AgentCore.command_router import CommandRouter
            return CommandRouter().resolve(words)

    def add(m, text):
        app, day = m.group("app").strip(), (m.group("d1") or m.group("d2") or "").lower()
        days = _days(day)
        now = clock()
        when = parse_when(normalize(m.group("when")), now)
        if when is None:
            return SkillResult("At what time? Say it with am or pm, like 9 am.", ok=False)
        if day == "today" and when.date() != now.date():
            return SkillResult("That time has already passed today, so I haven't planned anything.", ok=False)
        if day == "tomorrow" and when.date() == now.date():
            when += timedelta(days=1)
        intent = understand(f"open {app}")
        if intent is None or intent.action != "open_app":
            return SkillResult(f"I can only open apps I know at a set time, and I don't know '{app}'.", ok=False)
        item = {"app": app, "adapter": intent.adapter, "next": _next(when, days).isoformat(timespec="minutes"), "days": days}
        with _lock:
            _save(load() + [item])
        warn = audit_skill("schedule", "add", intent.adapter, "open an app at a set time", True)
        return SkillResult(f"Okay, I'll {_in_words(item, now)}. Say 'what is scheduled' to see it.", audit_warning=warn)

    def refuse(m, text):
        return SkillResult("By myself I can only open an app at a set time. Anything else needs you here, so I haven't planned it.", ok=False)

    def show(m, text):
        items = sorted(load(), key=lambda i: i["next"])
        if not items:
            return SkillResult("Nothing is scheduled.")
        more = f", and {len(items) - 6} more" if len(items) > 6 else ""
        return SkillResult("Scheduled: " + "; ".join(_in_words(i, clock()) for i in items[:6]) + more + ".")

    def cancel(m, text):
        which = (m.groupdict().get("which") or "").strip().lower()
        with _lock:
            items = load()
            gone = [i for i in items if not which or i["app"].lower() == which]
            if gone:
                _save([i for i in items if i not in gone])
        if not gone:
            return SkillResult(f"Nothing is scheduled{' for ' + which if which else ''}.", ok=False)
        warn = audit_skill("schedule", "cancel", str(len(gone)), "cancel scheduled openings", True)
        return SkillResult("Cancelled: " + "; ".join(_in_words(i, clock()) for i in gone[:6]) + ".", audit_warning=warn)

    return [
        Skill("schedule_show", [r"^(?:what(?:'s| is)|show|list|tell me)(?: me)? (?:the |my )?(?:scheduled?|scheduled (?:things|apps|openings))\??$"], show),
        Skill("schedule_cancel", [r"^(?:cancel|clear|delete|remove) (?:all )?(?:the |my )?schedules?$",
                                  r"^(?:cancel|clear|delete|remove) (?:the |my )?schedule for (?:the |my )?(?P<which>[\w .-]+?)$",
                                  r"^(?:don't|do not|stop) open(?:ing)? (?:the |my )?(?P<which>[\w .-]+?) (?:every ?day|daily|on weekdays|any ?more)$"], cancel, changes_state=True),
        Skill("schedule_add", [_OPEN], add, changes_state=True),
        Skill("schedule_refused", [_OTHER], refuse),
    ]
