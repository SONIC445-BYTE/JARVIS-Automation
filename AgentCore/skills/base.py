"""
Skills: built-in abilities of the modern brain that are not "control an app"
(reminders, volume, weather, camera...). Ported in v3.24 from the old brain
(co_brain.py and its feature folders) so that brain can be retired (D27, D28,
D30), with three rules the old code didn't keep:

1. Honest results. A skill returns what really happened; if a Windows-only
   library, the network, a device or a model is missing it says so.
2. Local first. Nothing leaves the PC unless the skill's own docstring says
   what is sent where (weather sends only a city name).
3. Audited. A skill that changes something (volume, brightness, a reminder)
   writes the same DEC-002 audit record as an app action, after acting, and
   warns if the record can't be written (same policy as UIExecutor).

Matching is anchored regex, checked BEFORE the app gate in IntentRouter, so
"remind me to open WhatsApp at 7 pm" schedules a reminder instead of opening
WhatsApp now. Patterns must therefore start with the skill's own words.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Callable, List, Optional, Pattern, Tuple

from AgentCore import halt


@dataclass
class SkillResult:
    text: str                 # what JARVIS says
    ok: bool = True
    audit_warning: str = ""   # non-empty if the audit record failed
    confirm: Optional[Callable[[], "SkillResult"]] = None  # text is a yes/no question; run this only after a yes
    verified: Optional[bool] = True  # None: done, but the result couldn't be seen
    recorded: bool = False    # the action engine already wrote the Ledger entry
    not_done: str = ""        # why the order was NOT done; text and confirm then only offer help ("you can show me")

    def spoken(self) -> str:
        return f"{self.text} ({self.audit_warning})" if self.audit_warning else self.text


def _was_stopped(name: str, said: str, changes_state: bool = True) -> SkillResult:
    warning = audit_skill(name, "stopped", "", said, ok=False) if changes_state else ""
    return SkillResult(halt.STOPPED, ok=False, audit_warning=warning or "", recorded=True)


def after_yes(name: str, said: str, run: Callable[[], SkillResult]) -> SkillResult:
    """What a skill does once the person said yes; a stop in the middle is written down too."""
    if halt.asked():
        return SkillResult(halt.NOT_BEGUN, ok=False, recorded=True)
    try:
        return run()
    except halt.Stopped:
        return _was_stopped(name, said)


@dataclass
class Skill:
    name: str
    patterns: List[str]
    handler: Callable[["re.Match", str], SkillResult]
    changes_state: bool = False
    _compiled: List[Pattern] = field(default_factory=list, repr=False)

    def __post_init__(self):
        self._compiled = [re.compile(p, re.IGNORECASE) for p in self.patterns]

    def match(self, text: str) -> Optional["re.Match"]:
        for rx in self._compiled:
            m = rx.match(text.strip())
            if m:
                return m
        return None


def audit_skill(skill: str, action: str, target: str, why: str, ok: bool, error: str = "") -> str:
    """Write the DEC-002 record for a state-changing skill. Returns "" on
    success, else a short warning to append to the spoken answer."""
    try:
        from AgentCore.audit_trail import emit_clinical_action
        res = emit_clinical_action(
            what_adapter=f"skill:{skill}", what_action=action, what_target=target,
            why=why, outcome_status="success" if ok else "failed",
            outcome_ok=ok, outcome_error=error or None,
        )
    except Exception as e:  # never let auditing hide the real result
        return f"audit record not written: {e}"
    if res.ok:
        return ""
    return ("audit record queued for retry" if getattr(res, "queued_to_fallback", False)
            else f"audit record not written: {res.error}")


class SkillRegistry:
    def __init__(self, skills: Optional[List[Skill]] = None):
        self._skills: List[Skill] = list(skills or [])

    def add(self, skill: Skill) -> None:
        self._skills.append(skill)

    @property
    def skills(self) -> List[Skill]:
        return list(self._skills)

    def find(self, text: str) -> Optional[Tuple[Skill, "re.Match"]]:
        for s in self._skills:
            m = s.match(text)
            if m:
                return s, m
        return None

    def run(self, text: str) -> SkillResult:
        """Handlers get the match (on the text as matched) and the user's
        ORIGINAL words, so stored text (a reminder) is never rewritten."""
        found = self.find(text)
        if not found:
            return SkillResult("I don't have a skill for that.", ok=False)
        skill, m = found
        if halt.asked():
            return SkillResult(halt.NOT_BEGUN, ok=False, recorded=True)
        try:
            return skill.handler(m, text.strip())
        except halt.Stopped:
            return _was_stopped(skill.name, text, skill.changes_state)
        except Exception as e:  # a skill bug must surface, not vanish
            return SkillResult(f"The {skill.name} skill failed: {type(e).__name__}: {e}", ok=False)
