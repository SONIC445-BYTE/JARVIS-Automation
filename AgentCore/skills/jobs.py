"""Voice commands for jobs with a name (AgentCore/jobs.py).

  "when I say morning round, open Chrome and then show the practice list"
  "call that morning round"           the steps JARVIS just did
  "what jobs do you know"
  "what is in the job morning round"
  "forget the job morning round"

Keeping and forgetting each need a yes. The name itself is understood in jarvis.py."""
from __future__ import annotations

from typing import List, Optional

from AgentCore import jobs as J

from .base import Skill, SkillResult, audit_skill

_JOB = r"(?:job|routine|shortcut)"
_CANT = "I can't get at my jobs on this PC, so nothing has changed."


def _steps(steps: List[str]) -> str:
    return "; ".join(f"{i}, {s}" for i, s in enumerate(steps, 1)) if len(steps) > 1 else steps[0]


def make_skills(jobs: Optional[J.Jobs] = None, router_factory=None) -> List[Skill]:
    kept, made = jobs or J.Jobs(), []

    def router():
        if not made:
            from AgentCore.intent_router import IntentRouter
            made.append((router_factory or IntentRouter)())
        return made[0]

    def careful(handler):
        def run(m, text) -> SkillResult:
            try:
                return handler(m, text)
            except J.CantKeep:
                return SkillResult(_CANT, ok=False)
        return run

    def offer(name: str, steps: List[str]) -> SkillResult:
        old, name = kept.find(name), J.key(name)

        def keep() -> SkillResult:
            try:
                kept.keep(J.Job(name, steps))
                found = kept.find(name)
                ok = found is not None and found.steps == steps
            except J.CantKeep:
                ok = False
            warn = audit_skill("jobs", "keep", name, "keep a job", ok, "" if ok else "not_kept")
            return SkillResult(f"Okay. Say '{name}' and I'll do it." if ok else _CANT, ok=ok, audit_warning=warn)
        if len(kept.all()) >= J.MOST and not old:
            return SkillResult(f"I already know {J.MOST} jobs. Say 'forget the job' and a name first.", ok=False)
        instead = f" That replaces the job I know by this name: {_steps(old.steps)}." if old else ""
        return SkillResult(f"When you say '{name}': {_steps(steps)}.{instead} I'll keep these words on this PC, so there should be nothing about a patient in them. Keep it? Say yes or no.", confirm=keep)

    def teach(m, text) -> SkillResult:
        name, steps, wrong = J.taught(text, router())
        return SkillResult(f"{wrong} I haven't kept anything.", ok=False) if wrong else offer(name, steps)

    def call_it(m, text) -> SkillResult:
        steps = J.last_steps()
        if not steps:
            return SkillResult("I don't have a job of several steps from the last ten minutes. Say it like: when I say morning round, open Chrome and then show the practice list.", ok=False)
        wrong = J.problem_with_name(m.group("name"), router())
        return SkillResult(f"{wrong} I haven't kept anything.", ok=False) if wrong else offer(m.group("name"), steps)

    def show(m, text) -> SkillResult:
        every = kept.all()
        if not every:
            return SkillResult("I don't know any jobs yet. Teach me one like this: when I say morning round, open Chrome and then show the practice list.")
        names = [f"'{j.name}'" for j in every]
        more = f", and {len(names) - 8} more" if len(names) > 8 else ""
        return SkillResult(f"I know {len(names)} job{'s' if len(names) > 1 else ''}: {', '.join(names[:8])}{more}. Say 'what is in the job' and a name to hear its steps.")

    def named(m) -> Optional[J.Job]:
        return kept.find(m.group("name")) or kept.like(m.group("name"))

    def tell(m, text) -> SkillResult:
        job = named(m)
        return SkillResult(f"'{job.name}': {_steps(job.steps)}.") if job else SkillResult(f"I don't know a job called '{J.key(m.group('name'))}'.", ok=False)

    def forget(m, text) -> SkillResult:
        job = named(m)
        if not job:
            return SkillResult(f"I don't know a job called '{J.key(m.group('name'))}', so there is nothing to forget.", ok=False)

        def gone() -> SkillResult:
            try:
                ok = kept.forget(job) and kept.find(job.name) is None
            except J.CantKeep:
                ok = False
            warn = audit_skill("jobs", "forget", job.name, "forget a job", ok, "" if ok else "not_forgotten")
            return SkillResult(f"Okay, I've forgotten '{job.name}'." if ok else _CANT, ok=ok, audit_warning=warn)
        return SkillResult(f"Forget the job '{job.name}' ({_steps(job.steps)})? Say yes or no.", confirm=gone)

    name = r"(?:called |named )?(?P<name>[\w' ]{3,60}?)"
    return [
        Skill("job_teach", [J._ABOUT.pattern, J._CALLED.pattern], careful(teach), changes_state=True),
        Skill("job_call", [rf"^(?:please )?(?:call (?:it|that|this)(?! (?:a|an|the|patient|person|man|woman|lady|child|number|token|one|back|off|in|out)\b)|(?:save|keep|remember) (?:it|that|this) as (?:a |the )?{_JOB}) {name}$"], careful(call_it), changes_state=True),
        Skill("job_list", [rf"^(?:what|which) {_JOB}s (?:do|can) you (?:know|do|have)\??$", rf"^(?:show|list|tell me)(?: me)? (?:my|all my|your|the|all the) {_JOB}s$"], careful(show)),
        Skill("job_tell", [rf"^what(?:'s| is) in (?:the|my) {_JOB} {name}\??$", rf"^what does (?:the|my) {_JOB} {name} do\??$"], careful(tell)),
        Skill("job_forget", [rf"^(?:please )?(?:forget|delete|remove) (?:the|my) {_JOB} {name}$"], careful(forget), changes_state=True),
    ]
