"""Opening apps by itself at a set time (blueprint, Phase 3c): "open WhatsApp every
day at 9 am".

The owner's rule (channel row 15): alone, JARVIS may only open, navigate and read.
So only opening can be scheduled; anything else is refused when it is asked for,
not at 9 o'clock. What was understood when it was asked is what runs: the words
are not read again. It runs through the same checks as a spoken order, and only
while nobody is talking to JARVIS. If the PC was off, it is not done late; JARVIS
says so (more than ten minutes late counts as missed). "What is scheduled" lists it all, "cancel ..." removes it.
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

_WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_DAYS = rf"{_WEEKDAY}s?(?:(?:,| and|, and) (?:every |on )?{_WEEKDAY}s?)*"
_REPEAT = rf"(?:every ?day|daily|each day|every (?:morning|evening|night|weekday|weekend|{_DAYS})|on (?:weekdays|weekends|{_WEEKDAY}s(?:(?:,| and|, and) (?:on )?{_WEEKDAY}s)*))"
_DAY = rf"(?:{_REPEAT}|today|tonight|tomorrow(?: morning| evening| night)?|(?:on |this ){_WEEKDAY})"
_CLOCK = rf"(?:{_SAID_WHEN}|at (?:noon|midday|midnight)|in half an hour)"
#: Said with "open", these mean "not now": a clock time anywhere, or a day at the end
#: ("open the daily report" is just a report). If the rest isn't understood, JARVIS
#: asks; it neither opens now nor guesses a day.
_OPEN = (r"^(?!.*\b(?:and then|then|and (?:type|write|send|play|search|close|open|press))\b)(?:please )?(?:open|launch|start) "
         rf"(?=.*\b{_CLOCK}(?!\w)|.+ (?:{_REPEAT}|tomorrow(?: \w+)?|(?:on |next |this ){_WEEKDAY}|tonight|this (?:evening|afternoon|night)|every (?:week|month|year|hour|\w+ (?:minutes|hours|days|weeks)))(?: please)?[.!?\s]*$)(?P<rest>.+)$")
#: A repeated order with a clock time that isn't opening. Not when the words may belong
#: to a note or a message: "message mom saying take it every day at 9 am".
_OTHER = (rf"^(?!.*\b(?:notepad|note pad|editor|note|saying|says|that|remind)\b)(?:please )?(?:close|quit|type|write|send|message|play|press|click|save|read|search|post|email|delete|run)\b"
          rf"(?=.*\b{_REPEAT}\b)(?=.*\b{_CLOCK}).+$")
_UNSURE = "I'm not sure when you mean, so I haven't opened or planned anything. Say it like 'open WhatsApp every day at 9 am', or 'tomorrow at 9 am'."
LATE = timedelta(minutes=10)
_lock = threading.Lock()


def _file() -> Path:
    return Path(os.environ.get("JARVIS_SCHEDULE_PATH") or Path(__file__).resolve().parents[2] / "state" / "schedule.json")


def _good(i) -> bool:
    """Exactly what this file writes; anything else is not run."""
    return (isinstance(i, dict) and all(isinstance(i.get(k), str) for k in ("app", "adapter", "next", "days"))
            and re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d", i["next"]) is not None and re.fullmatch(r"[0-6]{0,7}", i["days"]) is not None)


def load() -> List[Dict]:
    try:
        items = json.loads(_file().read_text(encoding="utf-8"))
        good = [i for i in items if _good(i)] if isinstance(items, list) else []
        for i in good:
            datetime.fromisoformat(i["next"])
        return good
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


def understand_time(rest: str, now: datetime) -> Optional[Dict]:
    """{"app", "next", "days"}, or None if any word is left that isn't understood."""
    for said, means in ((r"\bat (?:noon|midday)\b", "at 12 pm"), (r"\bat midnight\b", "at 12 am"), (r"\bin half an hour\b", "in 30 minutes")):
        rest = re.sub(said, means, rest, flags=re.I)
    clock = re.search(rf"\b{_SAID_WHEN}(?!\w)", rest, re.I)
    if not clock:
        return None
    left = " ".join((rest[:clock.start()] + " " + rest[clock.end():]).split())
    said = re.search(rf"\b{_DAY}(?!'|\w)", left, re.I)
    day = said.group().lower() if said else ""
    if said:
        left = " ".join((left[:said.start()] + " " + left[said.end():]).split())
    when = parse_when(normalize(clock.group()), now)
    named = sorted({_WEEK.index(d[:3]) for d in re.findall(_WEEKDAY, day)})
    repeat = re.fullmatch(_REPEAT, day) is not None
    if when is None or not left or repeat and clock.group().lower().startswith("in "):
        return None
    days = "" if not repeat else "".join(map(str, named)) if named else "01234" if "weekday" in day else "56" if "weekend" in day else "0123456"
    if day.startswith("tomorrow") and when.date() == now.date():
        when += timedelta(days=1)
    elif day == "tonight" and not (when.date() == now.date() and when.hour >= 17 or when.date() != now.date() and when.hour < 4):
        return None  # "tonight at 9 am"
    elif day == "today" and when.hour == when.minute == 0:
        return None  # "today at midnight": the one that was, or tonight?
    elif day == "today" and when.date() != now.date():
        return {"problem": "That time has already passed today, so I haven't planned anything."}
    elif named and not repeat:  # "on monday": the coming one, once. "Next monday" means two things: ask.
        when += timedelta(days=(named[0] - when.weekday()) % 7)
    while days and str(when.weekday()) not in days:
        when += timedelta(days=1)
    return {"app": re.sub(r"^(?:the|my) ", "", left.strip(" .,!?"), flags=re.I), "next": when.isoformat(timespec="minutes"), "days": days}


def _in_words(i: Dict, now: datetime) -> str:
    when, days = datetime.fromisoformat(i["next"]), i["days"]
    if not days:
        return f"open {i['app']} at {_say_time(when, now)}"
    names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    often = {"0123456": "every day", "01234": "on weekdays", "56": "on weekends"}.get(days) or "every " + " and ".join(names[int(d)] for d in days)
    return f"open {i['app']} {often} at {when.strftime('%I:%M %p').lstrip('0')}"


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
                while following <= now or str(following.weekday()) not in i["days"]:
                    following += timedelta(days=1)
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
        now = clock()
        said = re.sub(r"\s+please$", "", text.strip(" .!?"), flags=re.I)
        plan = understand_time(re.sub(r"^\s*(?:please\s+)?(?:open|launch|start)\s+", "", said, flags=re.I), now)
        if plan is None:
            return SkillResult(_UNSURE, ok=False)
        if "problem" in plan:
            return SkillResult(plan["problem"], ok=False)
        intent = understand(f"open {plan['app']}")
        if intent is None or intent.action != "open_app" or plan["app"].lower() != intent.target.lower():
            return SkillResult(f"I can only open an app I know at a set time, and I'm not sure what '{plan['app']}' is. I haven't planned anything.", ok=False)
        item = {**plan, "adapter": intent.adapter}
        with _lock:
            items = load()
            if any((i["adapter"], i["next"], i["days"]) == (item["adapter"], item["next"], item["days"]) for i in items):
                return SkillResult(f"That is already planned: {_in_words(item, now)}.")
            _save(items + [item])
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
