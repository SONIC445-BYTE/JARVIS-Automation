"""Built-in skills of the modern brain. See base.py for the rules."""
from __future__ import annotations

from typing import Optional

from .base import Skill, SkillRegistry, SkillResult, audit_skill
from .spoken import normalize

__all__ = ["Skill", "SkillRegistry", "SkillResult", "audit_skill", "normalize", "build_default_registry"]


def build_default_registry(reminder_store=None) -> SkillRegistry:
    from . import any_app, discharge, discharge_board, about_you, jobs, my_phone, opd, permissions, reminders, schedule, system, vision, weather
    reg = SkillRegistry()
    for s in (permissions.make_skills() + about_you.make_skills() + jobs.make_skills() + reminders.make_skills(reminder_store) + schedule.make_skills() + system.make_skills()
              + weather.make_skills() + vision.make_skills() + discharge.make_skills() + discharge_board.make_skills() + opd.make_skills() + my_phone.make_skills() + any_app.make_skills()):
        reg.add(s)
    return reg


class NormalizingRegistry(SkillRegistry):
    """Applies spoken-number normalisation before matching and running."""

    def find(self, text: str):
        return super().find(normalize(text))
