"""Jobs with a name (blueprint, Phase 3d, first form).

  "when I say morning round, open Chrome and then show the practice list"
  "morning round"                        ...and JARVIS does both, the usual way

A job is nothing but a list of orders that JARVIS already understands. It holds no code,
it can't do anything that the same words couldn't do, and it gives no permission: when
it is called, the orders go the usual way, with the plan, the questions before each step
and the choice between "ask" and "auto" (AgentCore/agent_loop.py). A job is kept only
after the person heard all of it and said yes, and only at this PC.

Asked for the same steps three times, JARVIS says once that they could be a job. For
that it keeps a fingerprint and a count of jobs of plain orders. What somebody typed,
sent, searched or noted isn't counted, and a job can't hold a note about a patient or
change a patient list.

Kept encrypted in ~/.jarvis/memory (AgentCore/memory_store.py). "Forget the job" removes it.
"""
from __future__ import annotations

import hashlib
import os
import re
import time
from dataclasses import dataclass
from difflib import SequenceMatcher
from pathlib import Path
from typing import List, Optional, Tuple

OFTEN = 3        # so many times the same steps, and JARVIS says that they could be a job
REMEMBERED = 600.0  # seconds: "call that morning round" after a job of several steps
MOST = 40
#: "When I say no, what happens?" teaches nothing: an order has to follow.
_AN_ORDER = r"(?=.*\b(?:open|launch|start|close|type|write|search|play|set|show|turn|mute|remind|read|check|go to|send|message|calculate|press|next patient|increase|decrease)\b)"
_ABOUT = re.compile(rf"^(?:please )?when(?:ever)? i say {_AN_ORDER}(?P<rest>\S.*)$", re.I)
_CALLED = re.compile(r"^(?:please )?(?:make|create|add|learn) (?:a |an )?(?:new )?(?:job|routine|shortcut|skill) (?:called |named )(?P<rest>\S.*)$", re.I)
_BETWEEN = re.compile(r"^[\s,.:;]*(?:(?:then|please|to|that|do|jarvis|you (?:should|must|have to)|i want you to|i mean)\b[\s,:]*)*", re.I)


_seen: List = [None, []]
_damaged: List[str] = []


def trouble() -> str:
    """To be said once: the file was half written, and what it held is gone from here."""
    if not _damaged:
        return ""
    name = _damaged.pop()
    return f"The file with your jobs and what I remember about you was damaged. I put it aside as {name} and start with an empty one."


def folder() -> Path:
    return Path(os.environ.get("JARVIS_MEMORY_DIR") or Path.home() / ".jarvis" / "memory")


class CantKeep(RuntimeError):
    """The jobs on this PC can't be read or written."""


@dataclass
class Job:
    name: str
    steps: List[str]


def key(name: str) -> str:
    """"Morning round, please." is "morning round"."""
    words = re.sub(r"[^a-z0-9 ]+", " ", (name or "").lower()).split()
    while words and words[0] in ("please", "jarvis", "hey", "okay", "ok", "do", "run", "my", "the"):
        words.pop(0)
    while words and words[-1] in ("please", "now", "jarvis"):
        words.pop()
    return " ".join(words)


def is_teaching(text: str) -> bool:
    return bool(_ABOUT.match(text or "") or _CALLED.match(text or ""))


class Jobs:
    def __init__(self, store=None):
        self._given = store

    def _store(self):
        """Read afresh each time: small, and never older than what is on the disk."""
        if self._given is not None:
            return self._given
        from AgentCore.memory_store import MemoryStore
        try:
            store = MemoryStore(store_dir=folder(), only_encrypted=True)
        except Exception as e:  # no key, a wrong key, a changed file: say so, never start empty
            raise CantKeep(type(e).__name__) from e
        if store.put_aside:
            _damaged[:] = [store.put_aside.name]
        return store

    def all(self) -> List[Job]:
        if self._given is None:
            try:
                f = (folder() / "memory_store.json").stat()
            except OSError:
                return []  # nothing was ever kept; asking must not make a key or a file
            now = (str(folder()), f.st_mtime_ns, f.st_size)
            if _seen[0] != now:  # every sentence is compared with the names, so it is read once
                _seen[:] = [now, self._read()]
            return list(_seen[1])
        return self._read()

    def _read(self) -> List[Job]:
        return [Job(v["name"], list(v["steps"])) for v in self._store().get_by_category("job").values()]

    # Used for what is kept about the person too (AgentCore/about_you.py): one store, one key.
    def kept(self, category: str) -> dict:
        if self._given is None and not (folder() / "memory_store.json").exists():
            return {}
        return dict(self._store().get_by_category(category))

    def write(self, key_: str, value, category: str) -> None:
        store = self._store()
        self._write(lambda: store.set(key_, value, category=category))

    def remove(self, key_: str) -> bool:
        store, gone = self._store(), []
        self._write(lambda: gone.append(store.delete(key_)))
        return bool(gone[0])

    def clear(self) -> bool:
        """Jobs, counts and what is kept about the person."""
        for category in ("job", "often", "you"):
            for k in list(self.kept(category)):
                self.remove(k)
        return not any(self.kept(c) for c in ("job", "often", "you"))

    def find(self, said: str) -> Optional[Job]:
        k = key(said)
        return next((j for j in self.all() if key(j.name) == k), None) if k else None

    def like(self, said: str) -> Optional[Job]:
        """A job whose name sounds nearly the same: only good for a question."""
        k = key(said)
        if len(k) < 6 or len(k.split()) > 6:
            return None
        near = [(SequenceMatcher(None, k, key(j.name)).ratio(), j) for j in self.all()]
        best = max(near, key=lambda n: n[0], default=(0, None))
        return best[1] if best[0] >= 0.8 else None

    def _write(self, what) -> None:
        try:
            what()
        except OSError as e:
            raise CantKeep(type(e).__name__) from e

    def keep(self, job: Job) -> None:
        store = self._store()
        self._write(lambda: store.set(f"job:{key(job.name)}", {"name": job.name, "steps": job.steps}, category="job"))

    def forget(self, job: Job) -> bool:
        store = self._store()
        gone = []
        self._write(lambda: gone.append(store.delete(f"job:{key(job.name)}")))
        return bool(gone and gone[0])

    def count(self, steps: List[str]) -> bool:
        """These steps were done. True once: when they have been done OFTEN times."""
        store = self._store()
        mark = "often:" + hashlib.sha256("|".join(key(s) for s in steps).encode()).hexdigest()[:32]
        n = int(store.get(mark, 0) or 0) + 1
        self._write(lambda: store.set(mark, n, category="often"))
        return n == OFTEN and not any([key(s) for s in j.steps] == [key(s) for s in steps] for j in self.all())


# -- what may be in a job ------------------------------------------------------

def _about_a_patient(step: str) -> bool:
    from AgentCore import agent_loop
    skill = agent_loop._skill_for(step)
    return agent_loop._kind(step) == "patient note" or skill.startswith(("opd_", "board_", "discharge_")) and skill not in agent_loop._READ_ONLY_SKILLS


def problem_with(steps: List[str], router) -> str:
    """"" if this can be a job: every step is an order that JARVIS understands by itself."""
    from AgentCore import agent_loop
    for s in steps:
        if _about_a_patient(s):
            return f"A job can't hold '{s}'. What is about a patient has to be said each time."
        if is_teaching(s) or agent_loop._skill_for(s).startswith("job"):
            return "A job can't teach me another job."
    whole = as_order(steps)
    if len(steps) > 1 and agent_loop.split_steps(whole) != steps:
        return "I couldn't keep these steps apart. Please say it with 'and then' between them."
    plan = agent_loop.plan(whole, router)
    return "" if plan.ok else plan.problem


def as_order(steps: List[str]) -> str:
    return " and then ".join(steps)


def _means_already(name: str, router) -> bool:
    """Does JARVIS do something when it hears this: an order, "save it", an answer, a goodbye?"""
    from AgentCore import agent_loop, followup, session_words
    from WakeService.answers import meaning
    if name in {re.sub(r"[^a-z0-9 ]", " ", w) for w in (*session_words.GOODBYE, *session_words.NEVER_MIND, *session_words.SHUT_DOWN)} or meaning(name):
        return True
    if re.match(r"^(?:save|close|quit|exit|delete|undo|stop|cancel|send|note|type)\b|^open (?:it|this|that)\b", name):
        return True  # half an order: "save it as fever" must never open something else
    if followup.order(name, followup.App("notepad", time.monotonic())) or agent_loop.is_multi_step(name):
        return True
    got = router.classify(name)
    resolved = got.extracted_entities.get("resolved_intent") if got.extracted_entities else None
    return got.handler not in ("llm", "action_platform_unknown") and not (got.handler == "action" and resolved is None)


def problem_with_name(name: str, router) -> str:
    words = key(name).split()
    if not 2 <= len(words) <= 5:
        return "A job needs a name of two to five words, like 'morning round'."
    if _means_already(key(name), router):
        return f"'{key(name)}' already means something to me, so I can't use it as a name."
    return ""


def taught(text: str, router) -> Tuple[str, List[str], str]:
    """(name, steps, problem) of "when I say morning round open Chrome and then ...". Nobody
    says where the name ends, so it ends where the rest is something JARVIS can do."""
    from AgentCore import agent_loop
    m = _ABOUT.match(text) or _CALLED.match(text)
    words, first = m["rest"].split(), ""
    for i in range(1, min(6, len(words))):
        rest = _BETWEEN.sub("", " ".join(words[i:]))
        if not rest or not (agent_loop._starts_with(rest, agent_loop._STEP_VERBS + agent_loop._MORE_VERBS) or agent_loop._skill_for(rest)):
            continue
        name = " ".join(words[:i]).strip(" ,.:;")
        if i == 1 and agent_loop._starts_with(name, agent_loop._STEP_VERBS):
            continue  # "when I say start my day open Chrome": the name isn't "start"
        steps = agent_loop.split_steps(rest)
        wrong = problem_with(steps, router)
        if not wrong:
            return name, steps, problem_with_name(name, router)
        first = first or wrong
    return "", [], first or "I didn't understand what the job should do. Say it like: when I say morning round, open Chrome and then show the practice list."


# -- the last job of several steps ----------------------------------------------

_last: List = [0.0, []]


def finished(steps: List[str], router, jobs: Optional[Jobs] = None) -> str:
    """After a job of several steps that worked: what to add to the answer, mostly ""."""
    from AgentCore import agent_loop
    if len(steps) < 2 or problem_with(steps, router):
        _last[:] = [0.0, []]
        return ""
    _last[:] = [time.monotonic(), list(steps)]
    if any(agent_loop._kind(s) in ("note", "words", "time", "press") for s in steps):
        return ""  # what was typed, sent or searched is nobody's business the next day
    try:
        often = (jobs or Jobs()).count(steps)
    except CantKeep:
        return ""
    return f" You've had me do these {len(steps)} steps {OFTEN} times. To make them one job, say 'call that' and a name, like 'call that morning round'." if often else ""


_CALL_THAT = re.compile(r"^(?:please )?call (?:it|that|this) (?!(?:a|an|the|patient|person|man|woman|lady|child|number|token|one|back|off|in|out|again)\b)(?P<name>[\w' ]{3,60})$", re.I)


def call_that(text: str) -> str:
    """"Call that morning round": only right after a job of several steps. At any other
    time these are everyday words ("call that nurse")."""
    m = _CALL_THAT.match((text or "").strip(" .!"))
    return f"save that as a job called {m['name']}" if m and last_steps() else text


def last_steps() -> List[str]:
    return list(_last[1]) if _last[1] and time.monotonic() - _last[0] < REMEMBERED else []
