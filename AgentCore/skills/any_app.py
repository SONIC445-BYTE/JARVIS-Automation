"""Voice commands for working inside any open app (platform_adapters/any_app).
Pressing and typing always ask first: only opening, navigating and reading may
ever run alone (owner decision, channel row 15)."""
from __future__ import annotations

from typing import List

from .base import Skill, SkillResult, audit_skill


def _do(kind: str, app: str, run) -> SkillResult:
    out = run()
    # The audit names the app and the kind of action, not what was on screen.
    warning = audit_skill("any_app", kind, f"app:{app}", f"{kind} in an app, after a spoken yes", ok=out.ok,
                          error="" if out.ok else out.code)
    return SkillResult(out.text, ok=out.ok, audit_warning=warning, verified=out.verified)


def make_skills(ui=None) -> List[Skill]:
    if ui is None:
        from platform_adapters import any_app as ui

    def options(m, text):
        app = m.group("app").strip(" ?.,")
        window, problem = ui.find_window(app)
        if window is None:
            return SkillResult(problem, ok=False)
        names = ui.list_names(window)
        if not names:
            return SkillResult(f"{app} doesn't show me any buttons, so I can't work inside it.", ok=False)
        return SkillResult(f"In {app} I can press: " + ", ".join(names) + ".")

    def press(m, text):
        app, name = m.group("app").strip(" ?.,"), m.group("name").strip(" ?.,'\"")
        window, problem = ui.find_window(app)
        if window is None:
            return SkillResult(problem, ok=False)
        el, problem = ui.find_control(window, name, ui.PRESSABLE)
        if el is None:
            return SkillResult(problem, ok=False)
        return SkillResult(f"Press '{name}' in {app}? Say yes or no.",
                           confirm=lambda: _do("press", app, lambda: ui.press(app, name)))

    def type_(m, text):
        app, field, words = (m.group(k).strip(" ?.,'\"") for k in ("app", "field", "words"))
        window, problem = ui.find_window(app)
        if window is None:
            return SkillResult(problem, ok=False)
        el, problem = ui.find_control(window, field, ui.TYPEABLE)
        if el is None:
            return SkillResult(problem, ok=False)
        return SkillResult(f"Type that into '{field}' in {app}? Say yes or no.",
                           confirm=lambda: _do("type", app, lambda: ui.type_into(app, field, words)))

    return [
        Skill("app_options", [r"^what can (?:i|you) (?:press|click|do) in (?P<app>.+)$",
                              r"^(?:list|show) (?:me )?(?:the )?buttons in (?P<app>.+)$"], options),
        Skill("app_press", [r"^(?:press|click|tap|choose) (?:on )?(?:the )?(?P<name>.+) in (?P<app>.+)$"], press,
              changes_state=True),
        Skill("app_type", [r"^(?:type|put|enter) (?P<words>.+) (?:into|in) the (?P<field>.+?) (?:box|field) in (?P<app>.+)$"],
              type_, changes_state=True),
    ]
