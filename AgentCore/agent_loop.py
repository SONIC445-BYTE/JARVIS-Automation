"""
Agent loop: plan only ("dry_run"), ask every time ("supervised"), and auto.

The person chooses by voice (AgentCore/permissions.py; owner's order, 23 Dec 2026).
feature_flags/agent_loop.yaml is the most that may be chosen on this installation.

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

Supervised ("ask every time", the default since 23 Dec 2026): JARVIS says the
plan and starts only after a yes. Steps that open an app, navigate or only read
then run one after another; every other step is asked about just before it. The
action planned is the action run: a step's words are never read as a command a
second time. It stops at the first step that failed, was refused, or could not
be SEEN to work, and says which steps were not done.

Auto: JARVIS says the plan and starts. A step is run without its own question only
if it is on the short lists below: things JARVIS already does at once when they are
said as a single order, and that can be undone. Messages, closing, saving, pressing
in other apps, patient lists and everything not on the lists still ask, and so does
typing into a note that already has text (it may be another patient's). A doubtful
medicine name is settled before the plan is made, in every mode. A search runs too,
as it does for a single order: its words go to the website and can't be called back.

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
import time
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional

from AgentCore import halt

FLAG_FILE = Path(__file__).resolve().parent.parent / "feature_flags" / "agent_loop.yaml"
BUILT_MODES = ("dry_run", "supervised", "auto")

# Action classes. Only the first three may ever run unattended (row 15).
OPEN, NAVIGATE, READ_ONLY = "open app", "navigate", "read only"
LOCAL_WRITE, SETTING, CLOSE, MESSAGE_PEOPLE, READ_MESSAGES, OTHER = (
    "write on this PC", "change a setting", "close something", "message people",
    "read people's messages", "other")
UNATTENDED_CLASSES = (OPEN, NAVIGATE, READ_ONLY)
START_MENU = "start_menu:open"  # an app without a connector: it can be opened, nothing more

_PEOPLE_ADAPTERS = {"whatsapp_desktop", "whatsapp_web", "telegram_desktop", "telegram_web", "gmail_browser", "twitter"}
#: In auto, besides opening, navigating and reading.
_AUTO_ACTIONS = {("text_editor", "send_message"), ("calculator", "calculate")}
_AUTO_SKILLS = {"reminders", "alarm", "volume_set", "volume_step", "mute", "brightness_set", "brightness_step", "mic_check", "speaker_check"}
_SEARCH_ADAPTERS = {"browser", "google", "youtube", "amazon", "spotify"}
_READ_ONLY_SKILLS = {"weather", "job_list", "job_tell", "about_show", "about_who", "greet", "opd_who", "opd_show", "opd_appointments", "board_show", "board_held", "board_story", "board_role", "board_can_leave", "board_longest", "board_late", "board_numbers", "schedule_show", "reminder_list", "reminders_list", "list_reminders", "brightness_get", "volume_get"}

# Words that start a new step. Adapter verbs plus the skills' openers.
_STEP_VERBS = (
    "open", "launch", "start", "close", "quit", "exit", "type", "write", "note", "save", "search", "play",
    "calculate", "send", "message", "text", "email", "mail", "tweet", "post", "read", "check", "go to",
    "navigate to", "new tab", "close tab", "remind", "wake me", "set", "turn", "mute", "unmute", "test", "what",
    "what's", "whats", "describe", "generate", "show", "tell", "increase", "decrease", "raise", "lower",
    "next patient", "find", "look up", "log", "capture", "remember", "print", "fill", "submit", "download", "upload",
)
#: These start a step too, but only after a plain order: "... and call the relatives"
#: may belong to a question, a message, a note or an alarm.
_MORE_VERBS = ("click", "press", "tap", "clear", "cancel", "delete", "switch", "update", "call", "bring", "push", "postpone", "reschedule", "book")
_NOTEPAD = r"(?:in|into|on|to) (?:the |my )?(?:notepad|note pad|(?:text )?editor)"
_POLITE_END = r"(?:\s+(?:please|for me|now|thanks|thank you))*\W*$"
_SAVE_IT = re.compile(rf"^save (?:it|this|that|the (?:note|file|document))(?: (?:as|to) \S.*)?{_POLITE_END}", re.I)
_BOX = r"\b(?:box|field) in (?:the )?\w+(?: \w+){0,2}"  # "type fever into the complaint box in Word"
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
    tool: str            # "adapter:<key>.<action>", "skill:<name>" or START_MENU
    action_class: str
    runs_alone_later: bool  # would it run unattended in the limited stage?
    intent: object = None   # the resolved action itself, for an adapter step
    free_in_auto: bool = False  # runs without its own question in auto mode


@dataclass
class Plan:
    goal: str
    steps: List[Step] = field(default_factory=list)
    problem: str = ""     # set when the plan is invalid; nothing may run
    asking: Optional[Step] = None  # the step a question is about; None: the whole plan

    @property
    def ok(self) -> bool:
        return bool(self.steps) and not self.problem


def _most_allowed() -> str:
    """feature_flags/agent_loop.yaml. Anything not built falls back to dry_run: a
    flag can never switch on code that does not exist."""
    try:
        import yaml
        value = (yaml.safe_load(FLAG_FILE.read_text(encoding="utf-8")) or {}).get("mode", "dry_run")
    except Exception:
        value = "dry_run"
    return value if value in BUILT_MODES else "dry_run"


def mode() -> str:
    """What the person chose, but never more than the flag allows."""
    from AgentCore import permissions
    chosen = {"off": "dry_run", "ask": "supervised", "auto": "auto"}[permissions.get("agent")]
    return min(chosen, _most_allowed(), key=BUILT_MODES.index)


def max_steps() -> int:
    try:
        import yaml
        return int((yaml.safe_load(FLAG_FILE.read_text(encoding="utf-8")) or {}).get("max_steps", 6))
    except Exception:
        return 6


_POLITE = re.compile(r"^(?:(?:please|kindly|hey|just|jarvis|ok|okay|can you|could you|would you|will you|i(?:'d| would)? (?:want|like|need) you to)\b[\s,]*)+", re.I)
_QUESTION = re.compile(r"^(?:what|what's|whats|why|how|who|when|where|which|is|are|do|does|did|can|could|"
                       r"should|would|will|tell me|explain|describe)\b", re.I)


def _clean(clause: str) -> str:
    return _POLITE.sub("", clause.strip()).strip()


def _starts_with(clause: str, words) -> bool:
    c = _clean(clause).lower()
    return any(c == w or c.startswith(w + " ") for w in words)


def _starts_with_verb(clause: str) -> bool:
    return _starts_with(clause, _STEP_VERBS)


def _aliases() -> set:
    """What the apps with a connector are called."""
    try:
        from AgentCore.command_router import CommandRouter
        return {a.lower() for cls in CommandRouter()._adapter_classes.values() for a in cls.PLATFORM_ALIASES}
    except Exception:
        return set()


def _names_an_app(clause: str) -> bool:
    c = f" {clause.lower()} "
    return any(f" {a} " in c for a in _aliases())


def _kind(clause: str) -> str:
    """"note", "words" (a message, a reminder, a search), "press", "time" (an alarm),
    "question", "order", or "" for anything else."""
    from AgentCore.command_router import _DICTATED
    from AgentCore.skills.opd import _NOTE as _PATIENT_NOTE
    said = _clean(clause)
    if _PATIENT_NOTE.match(said):
        return "patient note"
    if _DICTATED.fullmatch(said) or re.match(rf"^{_NOTEPAD}[\s,:]+(?:please )?(?:type|write|note)\b", said, re.I):
        return "note"
    if re.search(r"\b(?:alarm|reminder|wake me)\b", said, re.I):
        return "time"
    if _SAVE_IT.match(said):
        return "order"
    if _starts_with(said, _DICTATION_VERBS):
        return "words"
    if _starts_with(said, ("press", "click", "tap", "put", "enter")):
        return "press"
    if _QUESTION.match(said):
        return "question"
    return "order" if _starts_with(said, _STEP_VERBS + _MORE_VERBS) else ""


_own_skills: list = []


def _skill_for(clause: str) -> str:
    """The built-in skill these words would start, or ""."""
    if not _own_skills:
        from AgentCore.skills import NormalizingRegistry, build_default_registry
        _own_skills.append(NormalizingRegistry(build_default_registry().skills))
    found = _own_skills[0].find(_clean(clause))
    return found[0].name if found else ""


def _asks(clause: str) -> bool:
    """A whole question that a built-in skill answers without changing anything."""
    return _QUESTION.match(_clean(clause)) is not None and _skill_for(clause) in _READ_ONLY_SKILLS


def _opens_or_closes(clause: str) -> bool:
    """"open WhatsApp", "close it", with nothing left over."""
    said = _clean(clause)
    verb = _OPENING.match(said)
    # Not "close the window": wards have those too.
    return bool(verb) and (re.fullmatch(rf"(?:close|quit|exit) (?:it|this|that){_POLITE_END}", said, re.I) is not None or bool(_app_name(said[verb.end():])))


def _full_app_name(words: str) -> bool:
    """The whole name of an app, not a part: "file" is not File Explorer."""
    from platform_adapters.any_app import clean
    plain = lambda n: re.sub(r"\band\s+", "", clean(re.sub(r"^(?:microsoft|ms|google)\s+|\s+(?:app|application|program)$", "", n.strip(), flags=re.I)))  # noqa: E731
    name = plain(re.sub(rf"^(?:the|my)\s+|{_POLITE_END}", "", words.strip(), flags=re.I))
    return bool(name) and (name in {plain(a) for a in _aliases()} or name in {plain(a.get("Name", "")) for a in _start_apps()})


def _whole_order(clause: str, rest: str = "", inside: str = "") -> bool:
    """Is this an order by itself? "save it", "open WhatsApp", "next patient", "set an alarm
    for 6 am", "search dengue on google", "type ... in notepad". Not "check the pulse" or
    "start clopidogrel".

    `inside` a note that hasn't clearly ended the words may still be the note, so more is
    needed: "patient" (a note for the list: "clean the wound and close it"; there is nothing
    to save or close) or "notepad"."""
    from AgentCore.command_router import _DICTATED
    said = _clean(clause)
    skill = _skill_for(clause)
    if skill == "app_press" and inside:  # "press the gauze in the wound"
        skill = skill if _full_app_name(re.split(r"\bin\b", said, flags=re.I)[-1]) else ""
    if inside == "patient":
        verb = re.match(r"^(?:open|launch|close|quit|exit)\b", said, re.I)
        opens = bool(verb) and _full_app_name(said[verb.end():])
    else:
        opens = _SAVE_IT.match(said) is not None or _opens_or_closes(clause)
    return (opens or bool(skill) or _starts_with_verb(clause) and _names_an_app(clause) and (inside != "patient" or not _OPENING.match(said))
            or _DICTATED.fullmatch(said) is not None and re.search(rf"\b{_NOTEPAD}\b", clause + rest, re.I) is not None)


def _commas(text: str) -> str:
    """Where an opening or a note is complete, a comma or a full stop before the next
    order means "and": "open notepad, type hello in notepad, save it"."""
    out, rest = "", text
    while True:
        m = re.search(r"\s*[,.;]\s+(?!(?:and|then|after that)\b)", rest, re.I)
        if not m:
            return out + rest
        before, after = out + rest[:m.start()], rest[m.end():]
        clause = re.split(f"{_SEQUENCE}|{_AND}", before, flags=re.I)[-1]
        following = re.split(rf"[,.;]|{_SEQUENCE}|{_AND}", after, flags=re.I)[0]
        said = _clean(clause)
        opening = _opens_or_closes(clause) or bool(out) and bool(_app_name(clause))
        note = re.search(rf"\S\s+{_NOTEPAD}{_POLITE_END}", said, re.I) is not None and not re.search(rf"\b{_NOTEPAD}\b", after, re.I)
        if opening and (_starts_with_verb(after) or _app_name(following)) or note and _starts_with_verb(after) or _whole_order(following, after) and (opening or note):
            out, rest = f"{before} and ", after
        else:
            out, rest = out + rest[:m.end()], after


def words_end(clause: str) -> bool:
    """Does "type ..." say itself where its words end: "... in notepad"?"""
    return re.search(rf"(?:\b{_NOTEPAD}|{_BOX}){_POLITE_END}", clause, re.I) is not None


_BEDS = re.compile(r"^(?:please )?(?P<says>(?:the )?doctor says (?:that )?)?(?:the patients in )?beds? (?P<beds>[\w-]+(?:(?:\s*,\s*(?:and )?|\s+and\s+)(?:bed )?[\w-]+)+) (?P<rest>(?:can|may|cannot|can't|are|is|have|has|left|paid)\b.*)$", re.I)


def _each_bed(text: str) -> List[str]:
    """"Bed 4 and bed 5 can go home": one order for each, if JARVIS knows the order."""
    m = _BEDS.match(_clean(text).rstrip(" .!"))
    if not m:
        return []
    rest = re.sub(r"^(are|have)\b", lambda w: {"are": "is", "have": "has"}[w[0].lower()], m["rest"], flags=re.I)
    each = [f"{m['says'] or ''}bed {n} {rest}" for n in re.split(r"\s*,\s*(?:and )?(?:bed )?|\s+and\s+(?:bed )?", m["beds"], flags=re.I)]
    return each if all(_skill_for(e).startswith("board_") for e in each) else []


def split_steps(text: str) -> List[str]:
    """Split a request into step clauses. A boundary ("and", "then", "and
    then", "after that", ";") only counts when the words after it start a
    new step. Inside free text (after type / send / remind / search ...) it
    counts only for an explicit "then" / "and then" / "after that", and only
    once the free text has named its app: "remind me to open the
    window and then close the door" stays ONE reminder; "send hi to mom on
    whatsapp and then open notepad" is two steps (review A-1)."""
    from AgentCore.jobs import is_teaching
    if is_teaching(text):  # "when I say morning round, open Chrome and then ...": one order, to learn a job
        return [text.strip()]
    each = _each_bed(text)
    if each:
        return each
    tokens = re.split(f"({_SEQUENCE}|{_AND})", _commas(text.strip()), flags=re.I)
    out: List[str] = []
    current = tokens[0]
    i = 1
    while i < len(tokens):
        sep, piece = tokens[i], tokens[i + 1] if i + 1 < len(tokens) else ""
        i += 2
        explicit = bool(re.fullmatch(_SEQUENCE, sep, flags=re.I))
        kind, verb, said = _kind(current), _starts_with_verb(piece), _clean(current)
        rest = "".join(tokens[i:])
        step = ""
        if kind == "patient note":
            # Every word is the note, up to a clear order.
            app = re.match(r"^(?:open|launch|close|quit|exit)\b", _clean(piece), re.I)
            if explicit and _whole_order(piece, rest, "patient") or _skill_for(piece) in ("opd_next", "opd_call") or app and _full_app_name(_clean(piece)[app.end():]):
                step = piece
        elif kind == "note":
            # The note ends at "in notepad" (or at its box). Another app's name is part
            # of it: "type told mom on whatsapp and then check the pulse in notepad".
            ended = re.search(rf"(?:\b{_NOTEPAD}|{_BOX}){_POLITE_END}", current, re.I)
            ahead = re.match(rf"^(?:(?:type|write|note|(?:make|take|add|put|write|type) (?:down )?(?:a|the) (?:quick |new )?note) )?{_NOTEPAD}\b", said, re.I)
            more = re.search(rf"\b{_NOTEPAD}\b", piece + rest, re.I)
            if (verb and ended and (explicit or not more) or ended and explicit and _starts_with(piece, _MORE_VERBS)
                    or ended and _whole_order(piece, rest) or explicit and (ahead or not more) and _whole_order(piece, rest, "notepad")):
                step = piece
        elif kind == "words":
            # "send hi to mom on whatsapp | and then open notepad"
            step = piece if explicit and verb and _names_an_app(current) else ""
        elif kind == "press":
            # "press ok and cancel in word" is one button until its app is named.
            step = piece if re.search(r" in (?:the )?\w+(?: \w+){0,2}\W*$", said, re.I) and (explicit or verb or _starts_with(piece, _MORE_VERBS)) else ""
        elif kind in ("time", "question", ""):
            # "Bed 4 can go home and bed 5 can go home": two whole orders for the discharge board.
            # "What's the weather and what are my appointments": two whole questions.
            step = piece if verb or _skill_for(current).startswith("board_") and _skill_for(piece).startswith("board_") or _asks(current) and _asks(piece) else ""
            says = re.match(r"^(?:the )?doctor says (?:that )?", said, re.I)
            if step and says and _skill_for(piece) in ("board_may_go", "board_stop") and not re.match(r"^(?:the )?doctor\b", _clean(piece), re.I):
                step = says[0] + piece  # what the doctor says goes for the second bed too
        else:
            # After a plain order, "and then ..." is a step whatever its first word is, and
            # so is "open notepad and take a note", whose opening is complete. If no tool
            # can do it the plan says so; it used to be dropped without a word.
            opened = _OPENING.match(said)
            whole = bool(opened) and bool(_app_name(said[opened.end():])) and not _one_app(said[opened.end():], piece)
            step = _same_order(current, piece) or (piece if whole or explicit or verb or _starts_with(piece, _MORE_VERBS) else "")
        opens = re.match(r"^(?:open|launch|start|close|quit|exit)\b", _clean(piece), re.I)
        if not step and kind in ("note", "words") and opens and not rest and re.match(r"^(?:type|write)\b", said, re.I) and not re.search(_NOTEPAD, current, re.I) and _full_app_name(_clean(piece)[opens.end():]):
            step = piece  # "type hello and open calculator" only opened the calculator, and said "Done."
        if step:
            out.append(current)
            current = step
        else:
            current = f"{current}{sep}{piece}"
    out.append(current)
    # "open notepad and type hello and save it": no "in notepad" says where the words end,
    # but "and save it" as the last words of a note is an order.
    from AgentCore.followup import name_with_an_order, orders_at_the_end
    for i in range(len(out) - 1, 0, -1):
        if re.match(r"^(?:type|write)\b", _clean(out[i]), re.I) and not re.search(rf"{_NOTEPAD}|{_BOX}", out[i], re.I):
            words, orders = orders_at_the_end(out[i].strip(" ,.;"))
            if any(o.startswith("save") for o in orders) and len(words.split()) > 1 and not name_with_an_order(orders):
                out[i:i + 1] = [words, *orders]
    return [c.strip(" ,.;") for c in out if c.strip(" ,.;")]


_OPENING = re.compile(r"^(open|launch|start|close|quit|exit)\b", re.I)
_LITTLE = r"^(?:the|my|also|up)\s+|\s+(?:app|application|program|please|now|for me|too|as well)$"
_start_apps_seen = [0.0, []]


def _start_apps() -> list:
    """The Start menu, read at most twice a minute."""
    from platform_adapters import start_apps
    if time.time() - _start_apps_seen[0] > 30:
        _start_apps_seen[:] = [time.time(), start_apps.list_start_apps()]
    return _start_apps_seen[1]


def _app_name(words: str) -> str:
    """Just the name, if these words are nothing but the name of an app that has a
    connector or is in the Start menu; else ""."""
    name = words.strip(" ,.!?").lower()
    for _ in range(3):
        name = re.sub(_LITTLE, "", name)
    if name in _aliases():
        return name
    from platform_adapters import any_app
    apps = _start_apps() if name and len(name.split()) <= 4 else []
    return name if apps and any_app.match_start_app(name, apps)[0] is not None else ""


def _one_app(first: str, second: str) -> bool:
    """"Snip & Sketch" is one app."""
    return bool(_app_name(f"{first} and {second}") or _app_name(f"{first} & {second}"))


def _same_order(current: str, piece: str) -> str:
    """"open WhatsApp and Word": the second name means "open Word". "" if it isn't
    that ("open Snip and Sketch" is one app)."""
    said = _clean(current)
    verb = _OPENING.match(said)
    if not verb or _starts_with_verb(piece) and not _app_name(piece):
        return ""
    first, second = said[verb.end():], piece
    if not _app_name(second) or not _app_name(first) or _one_app(first, second):
        return ""
    return f"{verb.group(1).lower()} {piece.strip()}"


_AROUND_A_NAME = frozenset("a an the my your this new another again also too up please now for me us in on with to app apps application program window "
                           "web website site desktop browser computer pc laptop google microsoft ms version once more right quickly tab page".split())


def _too_much(clause: str) -> bool:
    """Words are left over after "open <app>", so something would be dropped."""
    said = _clean(clause).lower()
    verb = _OPENING.match(said)
    if not verb or not _names_another_thing(clause):
        return False
    rest = f" {re.sub(r'[^a-z0-9 ]', ' ', said[verb.end():])} "
    for name in sorted(_aliases(), key=len, reverse=True):
        rest = rest.replace(f" {name} ", " ")
    return bool(set(rest.split()) - _AROUND_A_NAME)


def _names_another_thing(clause: str) -> bool:
    """"open paint", "close paint": not the app of the step before. "close it" is."""
    c = _clean(clause)
    return bool(_OPENING.match(c)) and not re.fullmatch(r"\w+(?: (?:it|that|this|them|(?:the|this|that) (?:app|window|program)))?(?: again)?\W*", c, re.I)


def is_multi_step(text: str) -> bool:
    """Several steps, and at least one is not a question. Questions and chat
    ("what is X and what causes it", "tell me a joke and then another") go
    to normal routing as before (review A-1)."""
    clauses = split_steps(text or "")
    return len(clauses) > 1 and (not all(_QUESTION.match(_clean(c)) for c in clauses) or all(_skill_for(c).startswith("board_") or _asks(c) for c in clauses))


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
    c = re.sub(r"^(?:open|start) (?:a |the )?(?:new|another) tab\b", "new tab", c)
    c = re.sub(r"^close (?:the |this )tab\b", "close tab", c)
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
        if resolved is None and routed.handler != "skill" and last_adapter and not _names_another_thing(clause):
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
        if resolved is not None and resolved.action in ("open_app", "close_app") and _too_much(clause):
            # "open notepad, blah": only the opening would be done, and the rest dropped.
            result.problem = f"I'm not sure what you mean by the step '{clause}'."
            return result
        if resolved is not None:
            cls = _classify_action(resolved.adapter, resolved.action)
            result.steps.append(Step(clause, f"adapter:{resolved.adapter}.{resolved.action}", cls,
                                     cls in UNATTENDED_CLASSES, resolved,
                                     cls in UNATTENDED_CLASSES or (resolved.adapter, resolved.action) in _AUTO_ACTIONS))
            last_adapter = resolved.adapter
        elif routed.handler == "skill":
            name = routed.extracted_entities.get("skill", "") or "skill"
            if name.startswith(("permissions_", "words_")) and not name.endswith(("_show", "_age")):
                result.problem = "I change what I'm allowed to do only when you say that by itself."
                return result
            cls = READ_ONLY if name in _READ_ONLY_SKILLS else SETTING
            result.steps.append(Step(clause, f"skill:{name}", cls, cls in UNATTENDED_CLASSES,
                                     free_in_auto=cls in UNATTENDED_CLASSES or name in _AUTO_SKILLS))
        else:
            from platform_adapters import any_app, start_apps
            app, why_not = any_app.would_open(_clean(clause), _start_apps() if _OPENING.match(_clean(clause)) else [])
            if app:  # no connector, but the Start menu has it
                result.steps.append(Step(_clean(clause), START_MENU, OPEN, True, free_in_auto=True))
                last_adapter = ""
                continue
            gate = routed.extracted_entities.get("gate_result")
            name = getattr(gate, "platform_display_name", "") or ""
            if routed.handler == "action_not_installed" and name:
                why = f"{name} isn't installed on this PC"
            elif routed.handler == "action_no_adapter" and name:
                why = f"I can't control {name} yet"
            elif routed.handler == "ask_to_play":
                why = "it doesn't say which app should play it"
            elif _OPENING.match(_clean(clause)) and not start_apps.answered():
                why = "Windows didn't give me its list of apps in time, so I can't tell whether it is there. Please try again"
            else:
                why = "none of my tools can do that"
            why = why_not.rstrip(".") or why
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


def announce(p: Plan) -> str:
    """Auto: the plan, and which steps will still be asked about."""
    steps = "; ".join(f"{i}, {s.text}" for i, s in enumerate(p.steps, 1))
    asks = [str(i) for i, s in enumerate(p.steps, 1) if not s.free_in_auto]
    later = f" I'll ask you before step {' and '.join(asks)}." if asks else ""
    return f"I'm starting, {len(p.steps)} steps: {steps}.{later}"


def _questions(steps: List[Step], at: int) -> List[Step]:
    """The questions that follow each other from `at` on: skills that only look, and don't
    use the screen (the two lists open a window). Anything else shares one mouse, one
    keyboard and one front window."""
    n = at
    while n < len(steps) and steps[n].tool.startswith("skill:") and steps[n].tool[6:] in _READ_ONLY_SKILLS - {"opd_show", "board_show"}:
        n += 1
    return steps[at:n]


def _try(do: Callable[[Step], Done], step: Step) -> Done:
    try:
        return do(step)
    except halt.Stopped:
        return Done(False, False, halt.STOPPED)
    except Exception as e:
        return Done(False, False, f"Something went wrong ({type(e).__name__}).")


def run(p: Plan, do: Callable[[Step], Done], ask: Callable[[str], bool], say: Callable[[str], None],
        going: Callable[[], bool] = lambda: True, auto: bool = False, reason_to_ask: Callable[[Step], str] = lambda step: "") -> str:
    """Runs a plan one step at a time. Returns the closing sentence. `reason_to_ask`
    looks at the screen just before a step that auto would run without a question.

    Several questions in a row are looked up at the same time and answered in their order
    (Phase 3b, first form). One without an answer doesn't stop the other questions, but
    nothing that changes something is done after it."""
    if not p.ok:
        return describe(p)
    if auto:
        say(announce(p))
    elif not ask(offer(p)):
        return "Okay, I haven't done any of it."
    total = len(p.steps)

    def stopped(at: int, why: str) -> str:
        """`at`: steps before this one are done; this one may be half done."""
        left = "; ".join(s.text for s in p.steps[at:])
        why = why if why.endswith((".", "!", "?", "so")) else why + "."
        return f"{why} I stopped there." + (f" Not done: {left}." if left else "")
    unanswered: List[str] = []
    together = 0  # steps up to here were questions answered together
    for i, step in enumerate(p.steps, 1):
        if i <= together:
            continue
        if unanswered:
            return stopped(i - 1, f"I couldn't answer: {'; '.join(unanswered)}.")
        group = _questions(p.steps, i - 1)
        if len(group) > 1 and going():
            helpers = ThreadPoolExecutor(len(group), "question")
            try:
                for n, (asked, answer) in enumerate(zip(group, [helpers.submit(_try, do, s) for s in group]), i):
                    while going() and not answer.done():
                        wait([answer], timeout=0.1)
                    if not going():
                        return stopped(n - 1, "I was told to stop.")
                    got = answer.result()
                    if not got.ok or got.seen is not True:
                        unanswered.append(asked.text)
                    say(f"Step {n}: {got.text}" if got.ok else f"Step {n} didn't work: {got.text}")
            finally:
                helpers.shutdown(wait=False, cancel_futures=True)
            together = i - 1 + len(group)
            continue
        if not going():
            return stopped(i - 1, "I was told to stop.")
        free = step.free_in_auto if auto else step.action_class in UNATTENDED_CLASSES
        why = reason_to_ask(step) if auto and free else ""
        p.asking = step
        if (why or not free) and not ask(f"Step {i} of {total}: {_will_do(step)}. {why + ' ' if why else ''}Go ahead? Say yes or no."):
            return stopped(i - 1, f"Okay, not step {i}.")
        result = _try(do, step)
        if not result.ok and not going():
            return stopped(i, f"I was told to stop during step {i}, so it may be half done.")
        if not result.ok:
            return stopped(i, f"Step {i} didn't work: {result.text}")
        if result.seen is not True:
            return stopped(i, f"Step {i}: {result.text} I couldn't see for certain that it worked, so") if i < total else \
                f"Step {i}: {result.text} That was the last step, but I couldn't see for certain that it worked."
        say(f"Step {i}: {result.text}")
    if unanswered:
        return f"I couldn't answer: {'; '.join(unanswered)}." + (" The rest is done." if len(unanswered) < total else "")
    return f"All {total} steps are done, and each one was checked."
