"""
Phase 2a: extensible command architecture.

Resolves natural language into a AgentCore.intent.Intent by matching
adapter-declared platform aliases (AdapterBase.PLATFORM_ALIASES) and
action verbs (AdapterBase.ACTIONS) -- instead of a hardcoded per-platform
if/elif chain or a fixed
central verb enum (AgentCore/intent_planner.py's ActionType, 12 values,
no way to represent per-platform actions like Netflix play/pause).

Adding a new platform action means declaring it on that adapter's
ACTIONS list -- not editing this router or any central regex table. See
docs/command_architecture.md for the full rationale.

The shared data shape is AgentCore.intent.Intent.
"""
from __future__ import annotations

import re
from typing import Dict, Optional, Type

from AgentCore.intent import Intent
from platform_adapters.adapter_base import ActionSpec, AdapterBase
from platform_adapters.registry import create_default_adapters


class _NullLogger:
    """Adapters require a logger with .info(); this is used only to
    discover adapter classes/declarations, never to perform real actions."""

    def info(self, payload):
        pass

    def log_action(self, **kwargs):
        pass


_MESSAGE_MARKERS = (" saying ", " that says ", " saying: ", " with message ", " for ")
_TARGET_MARKERS = (" to ", " as ")
_MESSAGE_PREFIXES = (
    "send ", "message ", "text ", "write ", "email ", "mail ", "calculate ",
    "type ", "note ", "save ", "play ", "search ", "tweet ", "post ",
)

# Prepositions that introduce a target/trailing clause, not a verb. Verb
# matching is bounded to the text before the earliest of these -- a word
# inside a target name or trailing clause (e.g. "close" in "close-friend",
# "open" in "open-source-group") must never be mistaken for a different
# action's verb. _TARGET_MARKERS is included since target extraction and
# verb-scan bounding must agree on where the target starts.
_TRAILING_CONTEXT_MARKERS = _TARGET_MARKERS + (" from ", " on ", " in ", " about ")

# D17: see CommandRouter._default_adapter_classes(). Module-level so it is
# shared by every CommandRouter() in the process, not per-instance.
_DEFAULT_ADAPTER_CLASSES_CACHE: Optional[Dict[str, Type[AdapterBase]]] = None


class CommandRouter:
    """
    Resolves text -> Intent by matching declared platform aliases and
    action verbs, instead of a hardcoded per-platform chain or a fixed
    central action enum.
    """

    def __init__(self, adapter_classes: Optional[Dict[str, Type[AdapterBase]]] = None):
        self._adapter_classes = adapter_classes or self._default_adapter_classes()
        self._platform_aliases: Dict[str, str] = {}
        for key, cls in self._adapter_classes.items():
            for alias in cls.PLATFORM_ALIASES:
                self._platform_aliases[alias.lower()] = key

    @staticmethod
    def _default_adapter_classes() -> Dict[str, Type[AdapterBase]]:
        """Cached at module scope (D17): every unparameterized `CommandRouter()`
        used to reconstruct all 14 default adapters from scratch just to read
        off their types, which measured ~0.6-1s on this machine -- real cost
        paid on every call, not just the first, since nothing remembered the
        answer. The set of default adapter classes is fixed for the process
        (registry.py's imports don't change at runtime), so there is nothing
        to recompute after the first call. Populated once; every later
        CommandRouter() reuses it.
        """
        global _DEFAULT_ADAPTER_CLASSES_CACHE
        if _DEFAULT_ADAPTER_CLASSES_CACHE is None:
            instances = create_default_adapters(logger=_NullLogger(), dry_run=True)
            _DEFAULT_ADAPTER_CLASSES_CACHE = {key: type(instance) for key, instance in instances.items()}
        return _DEFAULT_ADAPTER_CLASSES_CACHE

    def resolve(self, text: str) -> Optional[Intent]:
        """Return an Intent if text names a known platform + a supported
        action for that platform, else None (caller should fall back to
        other classification).

        STRUCTURAL RULE (read before adding a new marker, verb, or
        matching step): every matching step in this method -- platform
        detection, verb detection, and any future one -- must scan only
        the "structure zone" computed by _structure_zone() below, never
        raw `text`/`lower` directly, and never the split-off message
        payload or the immediate target span. Four bugs were fixed one
        at a time before this rule was written down (message-body verb
        collision, target-name verb collision, trailing-clause verb
        collision, then this one -- payload text containing another
        platform's name misrouting or blocking resolution entirely,
        e.g. "search amazon for spotify gift cards" resolving to
        Spotify). All four were the same root cause: a matching step
        scanning payload/content text instead of command-structure text.
        _structure_zone() is the single enforcement point -- compute it
        once, scope every match to it, and this bug class cannot recur
        by a new step quietly re-implementing its own scan boundary.
        """
        lower = text.lower()

        # Compute message/target zones FIRST, before any matching --
        # this is pure syntactic marker-position processing, independent
        # of which platform or verb (if any) the text names.
        prefix_raw, prefix_lower, message, message_marker_found = _split_message(text, lower)
        platform_zone = _platform_scan_zone(prefix_lower)

        adapter_key = None
        matched_alias = ""
        for alias, key in self._platform_aliases.items():
            if alias in platform_zone and len(alias) > len(matched_alias):
                adapter_key = key
                matched_alias = alias

        # "Type close the window in notepad" closed Notepad, because a verb anywhere
        # counts below. So a note is recognised first (found 23 Dec 2026).
        note = self._dictated_note(text)
        if note is not None:
            return note

        if adapter_key is None:
            return None

        # Verb matching is bounded to the text before the earliest
        # trailing-context marker, so a word inside a target name or
        # trailing clause (e.g. "close" in "close-friend", "open" in
        # "open-source-group") is never mistaken for a different
        # action's verb. Multi-word verbs that legitimately contain one
        # of those marker words as part of the verb phrase itself (e.g.
        # browser's "go to", "navigate to") are matched against the
        # untruncated prefix instead, since truncating at " to " would
        # cut the verb phrase in half.
        verb_scan_lower = _bound_verb_scan(prefix_lower)

        adapter_cls = self._adapter_classes[adapter_key]
        # An order that starts by sending, posting or searching is that, whatever its
        # words say: "text mom close the door on whatsapp" closed WhatsApp.
        opening = re.sub(r"^(?:(?:please|jarvis)\b[\s,]*)+", "", lower.strip())
        carries = [(len(verb), spec) for spec in adapter_cls.ACTIONS if spec.requires_message for verb in spec.verbs
                   if re.match(rf"{re.escape(verb)}\b", opening)]
        matched_action: Optional[ActionSpec] = max(carries, key=lambda x: x[0])[1] if carries else None
        for spec in adapter_cls.ACTIONS if matched_action is None else ():
            for verb in spec.verbs:
                scan_text = prefix_lower if " " in verb else verb_scan_lower
                if _verb_matches(verb, scan_text):
                    matched_action = spec
                    break
            if matched_action:
                break

        if matched_action is None:
            return None

        # Bugfix (5th instance of the same "router hands adapters an
        # unclean value" family as extract_query() -- see adapter_base.py):
        # the leftover-prefix backfill below (verb + platform name, once
        # no explicit message marker is found) is only ever genuine
        # content for single-value actions (play/search/post, where
        # requires_target is False and the "message" field IS the whole
        # query). For two-field actions like send_message (requires_target
        # True, requires_message True), target and message are
        # independently real, dictated separately -- if no explicit
        # message marker (" saying ", " that says ", etc.) was found,
        # there is no message to backfill from, only router-internal
        # verb+platform text (e.g. "send whatsapp message to mom" with
        # no "saying" clause backfilling to "whatsapp message"). Gating
        # the backfill on requires_target stops it at the source instead
        # of trying to pattern-match the garbage back out afterwards.
        allow_message_backfill = not matched_action.requires_target
        target, message = _extract_target(prefix_raw, prefix_lower, message, allow_message_backfill,
                                          platform_alias=matched_alias)

        message_required_but_missing = (
            matched_action.requires_target and matched_action.requires_message and not message
        )

        return Intent(
            adapter=adapter_key,
            action=matched_action.name,
            target=target if (matched_action.requires_target and target) else matched_alias,
            # Review B1: an explicitly dictated payload ("search chrome FOR
            # sepsis guidelines") is kept even for actions that don't
            # require one; without a marker nothing leaks in.
            message=message if (matched_action.requires_message
                                 or (message_marker_found and matched_action.requires_target)) else "",
            message_required_but_missing=message_required_but_missing,
            source_text=text,
        )

    def _dictated_note(self, text: str) -> Optional[Intent]:
        """"Type <anything> in Notepad", "type in Notepad <anything>" or "in Notepad
        type <anything>": the words are the note, all of them, whatever they are.
        Reading them for orders, apps or people lost text ("relatives will search
        for the old report" was typed as "the old report") or did something else
        (found 23 Dec 2026). None: it isn't that."""
        said = text.strip()
        apps = [(self._platform_aliases[a], a, rf"(?:in|into|on|to|using|with)\s+(?:the\s+|my\s+)?{re.escape(a)}\b")
                for a in sorted(self._platform_aliases, key=len, reverse=True)]
        # The app at the end decides, before any app named elsewhere: "note to
        # calculate the clearance in notepad" (review of 4d375628).
        order = _DICTATED.fullmatch(said)
        if order:
            for key, alias, app in apps:
                end = re.search(rf"\s+{app}{_AFTERWARDS}$", order.group("rest"), re.IGNORECASE)
                if end:
                    return self._note(order, key, alias, order.group("rest")[:end.start()], text)
        for key, alias, app in apps:
            ahead = re.match(rf"{_POLITE}*{app}[\s,:]+(?=\S)", said, re.IGNORECASE)
            inner = _DICTATED.fullmatch(said[ahead.end():]) if ahead else None
            if inner:  # "in notepad type ..."
                return self._note(inner, key, alias, inner.group("rest"), text)
            middle = re.match(rf"{app}[\s,:]*", order.group("rest"), re.IGNORECASE) if order else None
            if middle:  # "type in notepad ..."
                return self._note(order, key, alias, order.group("rest")[middle.end():], text)
            if order and key == "text_editor" and re.search(rf"\s{app}(?:\s|[,;:.]+\s*\S)", order.group("rest"), re.IGNORECASE):
                return Intent(adapter=key, action="send_message", target=alias, source_text=text, meta={"unclear":
                              "I'm not sure where the note ends, so I didn't type anything. Say 'type', then the note, and 'in Notepad' last."})
        return None

    def _note(self, order: "re.Match", key: str, alias: str, note: str, text: str) -> Optional[Intent]:
        verb, note = (order.group("verb") or "note").lower(), note.strip()
        if re.fullmatch(_AFTERWARDS, " " + note):
            note = ""  # "type in notepad please"
        if order.group("verb") is None:
            note = re.sub(r"^(?:saying|that says|that|which says)\s+", "", note, flags=re.IGNORECASE)
        spec = next((x for x in self._adapter_classes[key].ACTIONS if verb in x.verbs and x.requires_message), None)
        if spec is None or spec.requires_target:
            return None  # a message to a person has a name in it: the general rules
        return Intent(adapter=key, action=spec.name, target=alias, message=note, source_text=text)


#: What may stand before the first real word of an order.
_POLITE = (r"(?:(?:please|kindly|jarvis|hey|ok|okay|now|then|just|(?:can|could|would|will) you|"
           r"i(?:'d| would)? (?:want|like|need) you to)\b[\s,]*)")
_DICTATED = re.compile(rf"{_POLITE}*(?:(?:write|type) a (?:quick |new )?note(?=\s+(?:saying|that says|(?:in|into|on) (?:the |my )?(?:notepad|text editor|editor))\b)|"
                       r"(?P<verb>type|write|note)|(?:make|take|add|put) (?:down )?(?:a|the) (?:quick |new )?note)\s+"
                       r"(?:down\s+)?(?P<rest>\S.*)", re.IGNORECASE | re.DOTALL)
_AFTERWARDS = r"(?:\s+(?:please|for me|now|thanks|thank you))*[.!?\s]*"


def _verb_matches(verb: str, lower_text: str) -> bool:
    return re.search(rf"\b{re.escape(verb)}\b", lower_text) is not None


def _bound_verb_scan(prefix_lower: str) -> str:
    """Return the leading portion of prefix_lower up to the earliest
    trailing-context marker, so target names / trailing clauses are
    excluded from single-word verb matching."""
    earliest = len(prefix_lower)
    for marker in _TRAILING_CONTEXT_MARKERS:
        idx = prefix_lower.find(marker)
        if idx != -1:
            earliest = min(earliest, idx)
    return prefix_lower[:earliest]


def _split_message(raw: str, lower: str):
    """Split off a dictated message payload using explicit boundary
    markers (" saying ", " that says ", etc.). Returns
    (prefix_raw, prefix_lower, message, marker_found) -- message is ""
    and marker_found is False if no marker is present at all (verb
    matching and target extraction then run against the whole text, as
    for commands with no separate payload like "open browser" or "go to
    google.com").

    Also handles a "dangling" marker -- the marker word present with
    nothing dictated after it (e.g. "...to mom saying" with the command
    cut off before any content), which the exact substring match above
    misses since it requires trailing content. Found via adversarial
    testing: without this, the marker word itself ("saying") silently
    leaks into whatever field consumes the rest of the prefix (usually
    the target, via _extract_target's " to "/" as " split) instead of
    being recognized as an attempted-but-empty message. marker_found is
    still True here (a message was clearly attempted), just with an
    empty result -- callers must NOT treat this the same as "no marker
    was ever present" (see CommandRouter.resolve()'s
    message_required_but_missing)."""
    for marker in _MESSAGE_MARKERS:
        if marker in lower:
            split_at = lower.find(marker)
            prefix_raw = raw[:split_at]
            prefix_lower = lower[:split_at]
            message = raw[split_at + len(marker):].strip()
            return prefix_raw, prefix_lower, message, True

    rstripped = lower.rstrip()
    for marker in _MESSAGE_MARKERS:
        dangling = " " + marker.strip()
        if rstripped.endswith(dangling):
            split_at = rstripped.rfind(dangling)
            prefix_raw = raw[:split_at]
            prefix_lower = lower[:split_at]
            return prefix_raw, prefix_lower, "", True

    return raw, lower, "", False


def _extract_target(prefix_raw: str, prefix_lower: str, message: str, allow_message_backfill: bool = True,
                    platform_alias: str = ""):
    """Extract the target from the (already message-marker-truncated)
    prefix using whichever of _TARGET_MARKERS (" to ", " as ") appears
    last. If no message was split off by _split_message, the text before
    that marker becomes the message instead (covers "send X to Y" with
    no "saying" marker, and "go to X" navigation-style commands with no
    separate payload). With no target marker at all, the whole prefix
    (verb-stripped, trailing-clause-trimmed) becomes the message --
    covers "play X on Y" / "note X" style commands.

    allow_message_backfill gates both of those backfill paths: the
    caller (CommandRouter.resolve()) sets it to False for actions that
    require an independently real target (send_message-shaped) -- for
    those, leftover verb+platform prefix text is never genuine dictated
    content (there's no "saying"-style marker convention for it to have
    come from), so backfilling it would just be router structure noise
    passed off as a message. When False and no explicit message was
    captured, message stays "" -- the caller reports this honestly via
    Intent.message_required_but_missing rather than silently using it."""
    target = ""
    split_at, marker = _find_last_target_marker(prefix_lower)
    if split_at != -1:
        target_raw = prefix_raw[split_at + len(marker):]
        target_lower = prefix_lower[split_at + len(marker):]

        # Trim any further trailing clause off the target itself, e.g.
        # "close-friend on whatsapp" -> "close-friend".
        cut = len(target_raw)
        for trailing_marker in _TRAILING_CONTEXT_MARKERS:
            if trailing_marker in _TARGET_MARKERS:
                continue
            idx = target_lower.find(trailing_marker)
            if idx != -1:
                cut = min(cut, idx)
        target = target_raw[:cut].strip()

        if not message and allow_message_backfill:
            message = _strip_verb_prefix(prefix_raw[:split_at].strip())
    elif not message and allow_message_backfill:
        # No target marker at all -- e.g. "play despacito on spotify".
        # Trim trailing clauses the same way target extraction does
        # ("on spotify" here), then strip the verb, so the platform name
        # or other trailing context doesn't end up embedded in the
        # message content.
        message = _strip_verb_prefix(_trim_platform_clause(prefix_raw, prefix_lower, platform_alias))

    return target, message


def _platform_scan_zone(prefix_lower: str) -> str:
    """Return prefix_lower (already message-marker-truncated by
    _split_message) with the immediate target span excised -- the
    content between a target marker and the next trailing-context
    marker, exactly what _extract_target() would extract as `target`.

    This is the platform-detection half of the structural rule
    documented on CommandRouter.resolve(): a platform mention inside
    the actual target/query content (e.g. "spotify" in "search amazon
    for spotify gift cards", or "telegram" in "send a whatsapp message
    to my telegram friend") must never be visible to platform-alias
    matching.

    The trailing clause AFTER the target is deliberately preserved
    (e.g. "on whatsapp" in "to close-friend on whatsapp" stays visible)
    -- that's the conventional position for a genuine platform mention
    in "do X to Y on PLATFORM" phrasing, and excluding it would break
    that already-working case.
    """
    split_at, marker = _find_last_target_marker(prefix_lower)
    if split_at == -1:
        return prefix_lower

    target_start = split_at + len(marker)
    target_lower = prefix_lower[target_start:]

    cut = len(target_lower)
    for trailing_marker in _TRAILING_CONTEXT_MARKERS:
        if trailing_marker in _TARGET_MARKERS:
            continue
        idx = target_lower.find(trailing_marker)
        if idx != -1:
            cut = min(cut, idx)

    return prefix_lower[:target_start] + " " + prefix_lower[target_start + cut:]


def _find_last_target_marker(prefix_lower: str):
    """Return (position, marker) of whichever _TARGET_MARKERS entry
    occurs closest to the end of prefix_lower, or (-1, "") if none is
    present."""
    best_pos = -1
    best_marker = ""
    for marker in _TARGET_MARKERS:
        pos = prefix_lower.rfind(marker)
        if pos > best_pos:
            best_pos = pos
            best_marker = marker
    return best_pos, best_marker


def _trim_trailing_clause(text_raw: str, text_lower: str) -> str:
    """Trim text at the earliest trailing-context marker (to/as/from/
    on/in/about), so a trailing platform mention or other clause doesn't
    end up embedded in extracted message content."""
    earliest = len(text_lower)
    for marker in _TRAILING_CONTEXT_MARKERS:
        idx = text_lower.find(marker)
        if idx != -1:
            earliest = min(earliest, idx)
    return text_raw[:earliest].strip()


def _trim_platform_clause(text_raw: str, text_lower: str, platform_alias: str) -> str:
    """Live-run fix (D34, 2026-12-22): "type patient in bed four is
    stable in notepad" was cut at the FIRST " in " (inside the dictated
    text) and typed only "patient". Cut instead at the LAST trailing
    marker whose clause names the platform ("in notepad"), so words like
    in/on/to/about inside the dictated content survive. With no platform
    clause after the content (e.g. "notepad type X"), fall back to the
    old earliest-marker trim."""
    if platform_alias:
        best = -1
        for marker in _TRAILING_CONTEXT_MARKERS:
            start = 0
            while True:
                idx = text_lower.find(marker, start)
                if idx == -1:
                    break
                if platform_alias in text_lower[idx + len(marker):]:
                    best = max(best, idx)
                start = idx + 1
        if best != -1:
            return text_raw[:best].strip()
    return _trim_trailing_clause(text_raw, text_lower)


def _strip_verb_prefix(text: str) -> str:
    """Strip a leading trigger verb (e.g. "calculate ", "type ") off a
    message so the adapter receives just the content -- "calculate 5
    plus 3" becomes "5 plus 3", not the whole phrase including the verb
    that routed it here."""
    for prefix in _MESSAGE_PREFIXES:
        if text.lower().startswith(prefix):
            return text[len(prefix):].strip()
    return text
