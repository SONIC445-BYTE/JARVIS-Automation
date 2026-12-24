"""Voice commands for working inside any open app (platform_adapters/any_app).
Pressing and typing always ask first: only opening, navigating and reading may
ever run alone (owner decision, channel row 15)."""
from __future__ import annotations

import re
from typing import List

from .base import Skill, SkillResult, audit_skill


def _do(kind: str, target, ui, run) -> SkillResult:
    out = run()
    # The audit names the program and the kind of action. Never the spoken app
    # name or the window title: either can hold a patient's name (review A6).
    warning = audit_skill("any_app", kind, f"app:{ui.process_name(target.window) or 'unknown'}",
                          f"{kind} in an app, after a spoken yes", ok=out.ok, error="" if out.ok else out.code)
    return SkillResult(out.text, ok=out.ok, audit_warning=warning, verified=out.verified)


_OPTIONS = [r"^what can i (?:press|click) in (?P<app>.+)$", r"^(?:list|show) (?:me )?(?:the )?buttons in (?P<app>.+)$"]
_PRESS = [r"^(?:press|click|tap) (?:on )?(?:the )?(?P<name>.+) in (?P<app>.+)$"]
_TYPE = [r"^(?:type|put|enter) (?P<words>.+) into the (?P<field>.+?) (?:box|field) in (?P<app>.+)$"]


def _said(patterns, text, m):
    """The user's ORIGINAL words. The registry matches on text where "seven"
    is already "7", which would change dictated doses (review A4)."""
    for p in patterns:
        got = re.match(p, text.strip().rstrip(".?!"), re.I)
        if got:
            return {k: v.strip(" ,'\"") for k, v in got.groupdict().items()}
    return {k: v.strip(" ?.,'\"") for k, v in m.groupdict().items()}


def make_skills(ui=None, picture=None, shown=None) -> List[Skill]:
    if ui is None:
        from platform_adapters import any_app as ui
    if picture is None:
        from platform_adapters import by_picture as picture
    if shown is None:
        from platform_adapters import show_me as shown

    def show_me(app: str, spoken: str, problem: str) -> SkillResult:
        """The button isn't there under that name. The person may click on it, once. Only when
        both looks simply found nothing: never where a screen was refused (passwords, cards), or
        couldn't be read, and never in a browser, where one program is many pages."""
        from AgentCore import about_you, jobs
        window, _ = ui.find_window(app)
        program = shown.program(window, app) if window is not None else ""
        if problem != f"I can't find '{spoken}' there." or not program or program in ui._BROWSERS or ui._for_a_person(spoken) or not jobs.key(spoken):
            return SkillResult(problem, ok=False)

        def watch() -> SkillResult:
            name, wrong = shown.watch(window, app)
            if wrong:
                return SkillResult(f"{wrong} I haven't kept anything.", ok=False)

            def keep() -> SkillResult:
                ok = about_you.keep_button(program, spoken, name)
                warning = audit_skill("any_app", "learn_a_button", f"app:{program}", "remember which button is meant, after a spoken yes", ok=ok, error="" if ok else "not_kept")
                return SkillResult(f"Okay. In {app}, '{spoken}' is '{name}' from now on. Say it again, and I'll press it." if ok else "I couldn't keep that on this PC.", ok=ok, audit_warning=warning)
            return SkillResult(f"That is '{name}'. Shall I press it when you say '{spoken}' in {app}? I'll keep both names on this PC, so there should be nothing about a patient in them. Say yes or no.",
                               confirm=keep)
        return SkillResult(f"{problem} You can show me: say yes, and then click on it once in {app}. That one click only shows it to me, it presses nothing.",
                           ok=False, not_done=problem, confirm=watch)

    def options(m, text):
        app = _said(_OPTIONS, text, m)["app"]
        window, problem = ui.find_window(app)
        if window is None:
            return SkillResult(problem, ok=False)
        names = ui.list_names(window)
        if not names:
            return SkillResult(f"{app} doesn't show me any buttons, so I can't work inside it.", ok=False)
        return SkillResult(f"In {app} I can press: " + ", ".join(names) + ".")

    def press(m, text):
        said = _said(_PRESS, text, m)
        target, problem = ui.aim(said["app"], said["name"], ui.PRESSABLE)
        if target is None and "can't find" in problem:  # a button labelled 7, called "seven"
            target, _ = ui.aim(said["app"], m.group("name").strip(" ?.,'\""), ui.PRESSABLE)
        if target is None and problem == f"I can't find '{said['name']}' there.":
            from AgentCore import about_you
            window, _ = ui.find_window(said["app"])
            meant = about_you.button(shown.program(window, said["app"]), said["name"]) if window is not None else ""
            if meant:  # shown once before
                target, again = ui.aim(said["app"], meant, ui.PRESSABLE)
                if target is None and "can't find" not in again:
                    return SkillResult(again, ok=False)
        if target is None and problem == f"I can't find '{said['name']}' there.":
            spot, by_eye = picture.aim(said["app"], said["name"])  # tier 2: the app hides its buttons
            if spot is None:
                return show_me(said["app"], said["name"], by_eye)
            return SkillResult(f"I can see the word '{spot.name}' in {said['app']}, but the app doesn't tell me that it's a button. "
                               "Click on it? Say yes or no.", confirm=lambda: _do("press_by_picture", spot, ui, lambda: picture.press(spot)))
        if target is None:
            return SkillResult(problem, ok=False)
        return SkillResult(f"Press '{target.name}' in {said['app']}? Say yes or no.",
                           confirm=lambda: _do("press", target, ui, lambda: ui.press(target)))

    def type_(m, text):
        said = _said(_TYPE, text, m)
        target, problem = ui.aim(said["app"], said["field"], ui.TYPEABLE)
        if target is None:
            return SkillResult(problem, ok=False)
        return SkillResult(f"Type '{said['words']}' into '{target.name}' in {said['app']}? Say yes or no.",
                           confirm=lambda: _do("type", target, ui, lambda: ui.type_into(target, said["words"])))

    return [Skill("app_options", _OPTIONS, options), Skill("app_press", _PRESS, press, changes_state=True),
            Skill("app_type", _TYPE, type_, changes_state=True)]
