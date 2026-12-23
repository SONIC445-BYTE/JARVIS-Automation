"""
Agent loop, stages 1 and 2 of 3: plan only (dry run), and supervised.

Owner decisions (shared channel rows 12 and 15, 22 Dec 2026):
  * the agent may only use REGISTERED tools: the platform adapters and the
    built-in skills. A step that names anything else makes the whole plan
    invalid. No shell, no generated code, no free-form network;
  * roll-out is dry run -> supervised -> limited autonomy. Widening is the
    owner's decision, per action class, on Boundary Ledger evidence;
  * unattended, when that stage comes: open app, navigate, read-only.
    Everything else asks. Messages to other people always ask;
  * "done" is decided by each step's on-screen check (Phase 6), never by
    a model saying so.

Supervised (built 23 Dec 2026, off until the owner turns it on): JARVIS says the
plan and starts only after a yes. Steps that open an app, navigate or only read
then run one after another; every other step is asked about just before it. The
action planned is the action run: a step's words are never read as a command a
second time. It stops at the first step that failed, was refused, or could not
be SEEN to work, and says which steps were not done.

What the dry run does: when a request has several steps ("open Notepad and
type X"), it breaks the request into steps, maps every step to a
registered tool, says the plan, logs it, and runs NOTHING. Until now such a
request quietly did only its first step.

Planning here is deterministic: clause splitting plus the same router the
single commands use. No model plans in this stage. Per the plan, a CPU-only
local model cannot plan open-ended work reliably, and screen content must
never go to a cloud planner (row 15).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

FLAG_FILE = Path(__file__).resolve().parent.parent / "feature_flags" / "agent_loop.yaml"
BUILT_MODES = ("dry_run", "supervised")  # limited is a later stage

# Action classes. Only the first three may ever run unattended (row 15).
OPEN, NAVIGATE, READ_ONLY = "open app", "navigate", "read only"
LOCAL_WRITE, SETTING, CLOSE, MESSAGE_PEOPLE, READ_MESSAGES, OTHER = (
    "write on this PC", "change a setting", "close something", "message people",
    "read people's messages", "other")
UNATTENDED_CLASSES = (OPEN, NAVIGATE, READ_ONLY)

_PEOPLE_ADAPTERS = {"whatsapp_desktop", "whatsapp_web", "telegram_desktop", "telegram_web", "gmail_browser", "twitter"}
_SEARCH_ADAPTERS = {"browser", "google", "youtube", "amazon", "spotify"}
_READ_ONLY_SKILLS = {"weather", "opd_who", "opd_show", "schedule_show", "reminder_list", "reminders_list", "list_reminders", "brightness_get", "volume_get"}

# Words that start a new step. Adapter verbs plus the skills' openers.
_STEP_VERBS = (
    "open", "launch", "start", "close", "quit", "exit", "type", "write", "note", "save", "search", "play",
    "calculate", "send", "message", "text", "email", "mail", "tweet", "post", "read", "check", "go to",
    "navigate to", "new tab", "close tab", "remind", "set", "turn", "mute", "unmute", "test", "what",
    "what's", "whats", "describe", "generate", "show", "tell", "increase", "decrease", "raise", "lower",
    "next patient", "find", "look up", "log", "capture", "remember", "print", "fill", "submit", "download", "upload",
)
# Verbs that carry free text after them (a message, a reminder, a note, a
# search). "and" inside that text never starts a new step; only an explicit
# "and then" / "then" / "after that" does.
_DICTATION_VERBS = ("type", "write", "note", "send", "message", "text", "email", "mail", "tweet", "post",
                    "remind", "log", "capture", "remember", "save", "search", "find", "look up", "play")
_SEQUENCE = r"(?:,?\s+and then\s+|,?\s+then\s+|,?\s+after that\s+|;\s*)"
_AND = r"(?:,?\s+and\s+)"


@dataclass
class Step:
    text: str
    tool: str            # "adapter:<key>.<action>" or "skill:<name>"
    action_class: str
    runs_alone_later: bool  # would it run unattended in the limited stage?
    intent: object = None   # the resolved action itself, for an adapter step


@dataclass
class Plan:
    goal: str
    steps: List[Step] = field(default_factory=list)
    problem: str = ""     # set when the plan is invalid; nothing may run

    @property
    def ok(self) -> bool:
        return bool(self.steps) and not self.problem


def mode() -> str:
    """Current stage from feature_flags/agent_loop.yaml. Anything not yet
    built falls back to dry_run: a flag can never switch on code that does
    not exist."""
    try:
        import yaml
        value = (yaml.safe_load(FLAG_FILE.read_text(encoding="utf-8")) or {}).get("mode", "dry_run")
    except Exception:
        value = "dry_run"
    return value if value in BUILT_MODES else "dry_run"


def max_steps() -> int:
    try:
        import yaml
        return int((yaml.safe_load(FLAG_FILE.read_text(encoding="utf-8")) or {}).get("max_steps", 6))
    except Exception:
        return 6


_POLITE = re.compile(r"^(?:(?:please|jarvis|ok|okay|can you|could you|would you|will you)\b[\s,]*)+", re.I)
_QUESTION = re.compile(r"^(?:what|what's|whats|why|how|who|when|where|which|is|are|do|does|did|can|could|"
                       r"should|would|will|tell me|explain|describe)\b", re.I)


def _clean(clause: str) -> str:
    return _POLITE.sub("", clause.strip()).strip()


def _starts_with(clause: str, words) -> bool:
    c = _clean(clause).lower()
    return any(c == w or c.startswith(w + " ") for w in words)


def _starts_with_verb(clause: str) -> bool:
    return _starts_with(clause, _STEP_VERBS)


def _names_an_app(clause: str) -> bool:
    try:
        from AgentCore.command_router import CommandRouter
        aliases = [a.lower() for cls in CommandRouter()._adapter_classes.values() for a in cls.PLATFORM_ALIASES]
    except Exception:
        return False
    c = f" {clause.lower()} "
    return any(f" {a} " in c for a in aliases)


def split_steps(text: str) -> List[str]:
    """Split a request into step clauses. A boundary ("and", "then", "and
    then", "after that", ";") only counts when the words after it start a
    new step. Inside free text (after type / send / remind / search ...) it
    counts only for an explicit "then" / "and then" / "after that", and only
    once the free text has named its app: "remind me to open the
    window and then close the door" stays ONE reminder; "send hi to mom on
    whatsapp and then open notepad" is two steps (review A-1)."""
    tokens = re.split(f"({_SEQUENCE}|{_AND})", text.strip(), flags=re.I)
    out: List[str] = []
    current = tokens[0]
    i = 1
    while i < len(tokens):
        sep, piece = tokens[i], tokens[i + 1] if i + 1 < len(tokens) else ""
        i += 2
        dictating = _starts_with(current, _DICTATION_VERBS)
        # Inside free text, a boundary counts only once that text already
        # named its app ("send hi to mom on whatsapp | and then open notepad");
        # "type if pressure drops then open the valve in notepad" stays one.
        explicit = bool(re.fullmatch(_SEQUENCE, sep, flags=re.I))
        if _starts_with_verb(piece) and (not dictating or (explicit and _names_an_app(current))):
            out.append(current)
            current = piece
        else:
            current = f"{current}{sep}{piece}"
    out.append(current)
    return [c.strip(" ,.;") for c in out if c.strip(" ,.;")]


def is_multi_step(text: str) -> bool:
    """Several steps, and at least one is not a question. Questions and chat
    ("what is X and what causes it", "tell me a joke and then another") go
    to normal routing as before (review A-1)."""
    clauses = split_steps(text or "")
    return len(clauses) > 1 and not all(_QUESTION.match(_clean(c)) for c in clauses)


def _classify_action(adapter: str, action: str) -> str:
    if action in ("open_app", "new_tab"):
        return OPEN
    if action == "read_unread":
        # Reading other people's messages aloud in a clinic is a privacy
        # question for the owner (review note); asks until he decides.
        return READ_MESSAGES if adapter in _PEOPLE_ADAPTERS else READ_ONLY
    if action in ("close_app", "close_tab"):
        return CLOSE
    if adapter in _PEOPLE_ADAPTERS and action == "send_message":
        return MESSAGE_PEOPLE
    if adapter in _SEARCH_ADAPTERS and action in ("send_message", "play"):
        return NAVIGATE
    if action in ("send_message", "save_file"):
        return LOCAL_WRITE
    return OTHER  # calculate and anything new: asks, until the owner says otherwise


def _alias(adapter_key: str) -> str:
    try:
        from AgentCore.command_router import CommandRouter
        cls = CommandRouter()._adapter_classes.get(adapter_key)
        return cls.PLATFORM_ALIASES[0] if cls and cls.PLATFORM_ALIASES else ""
    except Exception:
        return ""


def _verb_matches(clause: str, resolved) -> bool:
    """The clause's own first word(s) must be one of the resolved action's
    declared verbs, or a plain open/launch for open_app."""
    try:
        from AgentCore.command_router import CommandRouter
        cls = CommandRouter()._adapter_classes.get(resolved.adapter)
        spec = next((a for a in cls.ACTIONS if a.name == resolved.action), None) if cls else None
        verbs = list(spec.verbs) if spec else []
    except Exception:
        return True  # can't check: don't block on our own error
    c = _clean(clause).lower()
    if c.startswith(("go to ", "navigate to ")) and resolved.action in ("send_message", "open_app"):
        return True
    # Review A-2: the clause must START with one of the action's own verbs.
    # "my note says open notepad" is not an instruction to open Notepad.
    return any(c == v or c.startswith(v + " ") for v in verbs)


def plan(goal: str, router) -> Plan:
    """Map every clause to a registered tool, or say which one it can't."""
    result = Plan(goal=goal)
    clauses = split_steps(goal)
    if len(clauses) > max_steps():
        result.problem = f"That's {len(clauses)} steps; I plan at most {max_steps()} at a time."
        return result
    last_adapter = ""
    for clause in clauses:
        routed = router.classify(clause)
        resolved = routed.extracted_entities.get("resolved_intent") if routed.handler == "action" else None
        if resolved is None and routed.handler != "skill" and last_adapter:
            # "open notepad and type X": the second step means the same app.
            alias = _alias(last_adapter)
            if alias:
                retry = router.classify(f"{clause} in {alias}")
                if retry.handler == "action" and retry.extracted_entities.get("resolved_intent") is not None:
                    routed, resolved = retry, retry.extracted_entities["resolved_intent"]
        if resolved is not None and not _verb_matches(clause, resolved):
            # e.g. "type open the window" resolving to open_app: the
            # router read a word of the dictated text as the action.
            result.problem = f"I'm not sure what you mean by the step '{clause}'."
            return result
        if resolved is not None:
            cls = _classify_action(resolved.adapter, resolved.action)
            result.steps.append(Step(clause, f"adapter:{resolved.adapter}.{resolved.action}", cls,
                                     cls in UNATTENDED_CLASSES, resolved))
            last_adapter = resolved.adapter
        elif routed.handler == "skill":
            name = routed.extracted_entities.get("skill", "") or "skill"
            cls = READ_ONLY if name in _READ_ONLY_SKILLS else SETTING
            result.steps.append(Step(clause, f"skill:{name}", cls, cls in UNATTENDED_CLASSES))
        else:
            gate = routed.extracted_entities.get("gate_result")
            name = getattr(gate, "platform_display_name", "") or ""
            if routed.handler == "action_not_installed" and name:
                why = f"{name} isn't installed on this PC"
            elif routed.handler == "action_no_adapter" and name:
                why = f"I can't control {name} yet"
            elif routed.handler == "ask_to_play":
                why = "it doesn't say which app should play it"
            else:
                why = "none of my tools can do that"
            result.problem = f"I can't plan the step '{clause}': {why}."
            return result
    return result


def describe(p: Plan) -> str:
    if not p.ok:
        return f"{p.problem} So I haven't done any of it."
    steps = "; ".join(f"{i}, {s.text}" for i, s in enumerate(p.steps, 1))
    return (f"Here's my plan, {len(p.steps)} steps: {steps}. "
            "I'm in plan-only mode, so I haven't done any of it. Say each step on its own to run it.")


def respond(goal: str, router) -> tuple:
    """Returns (spoken reply, plan). In dry_run nothing is executed."""
    p = plan(goal, router)
    print(f"[Agent] mode={mode()} goal={goal!r} ok={p.ok} problem={p.problem!r}")
    for i, s in enumerate(p.steps, 1):
        print(f"[Agent]   {i}. {s.tool}  ({s.action_class}; "
              f"{'would run alone later' if s.runs_alone_later else 'would ask first'})  <- {s.text!r}")
    return describe(p), p


# ---------------------------------------------------------------- supervised

@dataclass
class Done:
    ok: bool
    seen: Optional[bool]   # True: seen on the screen; None: could not be confirmed
    text: str


def _will_do(step: Step) -> str:
    """What the yes is for: the words that will really be written, not only the
    words that were said (review N3 of 6899ab8b)."""
    message = getattr(step.intent, "message", "")
    return f"{step.text}. The words are: '{message}'" if message else step.text


def offer(p: Plan) -> str:
    steps = "; ".join(f"{i}, {s.text}" for i, s in enumerate(p.steps, 1))
    return f"Here's my plan, {len(p.steps)} steps: {steps}. Shall I start? Say yes or no."


def run(p: Plan, do: Callable[[Step], Done], ask: Callable[[str], bool], say: Callable[[str], None],
        going: Callable[[], bool] = lambda: True) -> str:
    """Runs an accepted plan one step at a time. Returns the closing sentence."""
    if not p.ok:
        return describe(p)
    if not ask(offer(p)):
        return "Okay, I haven't done any of it."
    total = len(p.steps)

    def stopped(at: int, why: str) -> str:
        """`at`: steps before this one are done; this one may be half done."""
        left = "; ".join(s.text for s in p.steps[at:])
        why = why if why.endswith((".", "!", "?", "so")) else why + "."
        return f"{why} I stopped there." + (f" Not done: {left}." if left else "")
    for i, step in enumerate(p.steps, 1):
        if not going():
            return stopped(i - 1, "I was told to stop.")
        if step.action_class not in UNATTENDED_CLASSES and not ask(f"Step {i} of {total}: {_will_do(step)}. Go ahead? Say yes or no."):
            return stopped(i - 1, f"Okay, not step {i}.")
        try:
            result = do(step)
        except Exception as e:
            result = Done(False, False, f"Something went wrong ({type(e).__name__}).")
        if not result.ok:
            return stopped(i, f"Step {i} didn't work: {result.text}")
        if result.seen is not True:
            return stopped(i, f"Step {i}: {result.text} I couldn't see for certain that it worked, so") if i < total else \
                f"Step {i}: {result.text} That was the last step, but I couldn't see for certain that it worked."
        say(f"Step {i}: {result.text}")
    return f"All {total} steps are done, and each one was checked."
