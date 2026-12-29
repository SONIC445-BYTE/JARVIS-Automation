"""
JARVIS - Voice Assistant with Conversational Intelligence
============================================================
Single entry point for all JARVIS functionality.

Usage:
  python jarvis.py              # Conversation mode (same as --convo)
  python jarvis.py --convo      # Conversational mode with LLM (offline)
  python jarvis.py --service    # One command per wake word, same brain as
                                 # --convo, then back to sleep
  python jarvis.py --background # Same as --convo, minimal console output
                                 # (--daemon is a deprecated alias for this)
  python jarvis.py --convo --setup  # Re-run the first-run walkthrough
                                     # (banner + installed-app scan) even
                                     # if it already ran once. Combine
                                     # with --convo/--background/--service;
                                     # also reachable mid-session by
                                     # saying "run setup again".

Features:
- FREE Vosk-only wake detection
- Local LLM via Ollama (offline, CPU-safe)
- Offline TTS (Piper/SAPI)
- Multi-turn conversation
- Intent routing (action vs chat)
- State machine: SLEEP → WAKE → LISTEN → THINK → SPEAK → LISTEN
"""

import os
import re
import sys

# Diagnosed root cause of the wake-word "detection failure" report: this
# codebase's console output uses Unicode symbols (arrow, checkmark,
# bullet -- e.g. jarvis.py's own _set_state() below, wake_detector.py's
# detection prints) but never forces a Unicode-capable stdout encoding.
# On a Windows console defaulting to the legacy cp1252 codepage (the
# common case -- confirmed live on this machine: sys.stdout.encoding was
# 'cp1252'), the very first state transition print in
# PersistentWakeService.start() (SLEEP, before wake detection is even
# started) raises an uncaught UnicodeEncodeError and crashes the whole
# process -- after ~15-20s of visible model-loading output, which is
# exactly what "hangs then wake word never works" looks like from the
# outside. Reconfiguring here, before any other import (some of which
# print during import, e.g. LLMEngine), fixes every current and future
# Unicode-symbol print in one place rather than patching each call site
# -- errors='replace' is a second line of defense so an unexpected
# character degrades to '?' instead of crashing.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass
del _stream

import queue
import time
import threading
from dataclasses import dataclass
from enum import Enum
from typing import Optional, Dict, Any

# Core imports
from AgentCore import boundary_ledger
from AgentCore import clinical_fact_guard
from AgentCore import code_writing, halt, open_chat
from AgentCore import stays_here
from AgentCore.skills.base import after_yes
from AgentCore.stays_here import StaysHere

# Phase 5b (v3.26): the old brain (co_brain.py, its browser speech
# recogniser NetHyTechSTT, Automation_Brain.py and their feature files) is
# gone. Every mode now runs PersistentWakeService below: local Vosk speech,
# the modern router, skills and adapters. Closes D8, D27, D28, D30.

# Learning System (guarded — only active when feature flag ON)
try:
    from AgentCore.learning_system import LearningSystem
    from AgentCore.learning_system.feature_gate import FeatureGate
    _learning_gate = FeatureGate()
    _LEARNING_AVAILABLE = True
except ImportError:
    _LEARNING_AVAILABLE = False
    _learning_gate = None

    _learning_gate = None

# Two-Tier Coding Engine (Sprint: Code Engine)
try:
    from AgentCore.feature_gate import is_enabled
    if is_enabled("code_engine"):
        from AgentCore.code_engine.engine import CodeEngine
        CODE_ENGINE = CodeEngine()
        print("[Service] Code Engine ENABLED")
    else:
        CODE_ENGINE = None
except ImportError:
    CODE_ENGINE = None

import json


# --- ADDITION (safe coding mode hook) ---
import os
import sys
# Check for environment variable or CLI flag
if os.environ.get("JARVIS_CODE_MODE") == "1" or "--enable-code" in sys.argv:
    try:
        from AgentCore.code_engine.engine import CodeEngine
        # lazy singleton or overwrite existing if new mode requested
        if 'CODE_ENGINE' not in globals() or CODE_ENGINE is None:
            CODE_ENGINE = CodeEngine()
            print(f"[Service] Safe Code Mode ENABLED")
    except ImportError as e:
        print(f"[Service] Safe Code Mode FAILED to load: {e}")
        CODE_ENGINE = None
else:
    # If not explicitly enabled via new mode, keep existing CODE_ENGINE or set to None
    # The existing logic above (lines 50-60) might have set it.
    # But if we want to ensure we don't accidentally enable it without the flag:
    # The prompt implies this mode is exclusive/explicit?
    # "By default the CodeEngine is behind a feature flag; test by enabling code mode via CLI flag..."
    # If I set it to None here, I disable the old logic.
    # I will respect existing logic if it was enabled, otherwise None.
    if 'CODE_ENGINE' not in globals():
        CODE_ENGINE = None
# --- END ADDITION ---


def _code_result_is_success(result: Dict) -> bool:
    """
    Interpret a CodeEngine.handle_command() result dict.

    CodeEngine.handle_command() never returns a "success" key -- its
    contract is dry_run/patch_summary/patch_diff/file_path/sandbox_path
    only. Success semantics are decided here, on the caller side, rather
    than faked into engine.py's return contract: a dry run is a success
    if it actually produced a patch summary, and a write is a success if
    it actually produced a file path.
    """
    if result.get("dry_run", True):
        return bool(result.get("patch_summary"))
    return bool(result.get("file_path"))


def handle_rhinal_capture(text: str, capture_text: str) -> str:
    """
    The `elif intent.handler == "rhinal_capture":` dispatch branch, as a
    real callable rather than code buried inside _conversation_loop's
    method body.

    Extracted for two reasons. First, tests/test_rhinal_dispatch.py used
    to *mirror* this branch's logic in the test file itself (a documented
    but fragile precedent) -- a mirror can pass while the real branch is
    broken, which is exactly the wrong property for the audit path of an
    external clinical-adjacent write. Second, the audit wiring below is
    the kind of thing that must be tested against the real code, not a
    copy of it. Nothing about the routing changed: the loop still reaches
    this the same way, still outside CommandRouter/ResolutionGate/
    AdapterBase, for the reasons in the call site's comment.

    DEC-002 (D15, rhinal_capture half): rhinal_capture is a real network
    write into the physician's external RHINAL vault, and until now it
    emitted no who/what/when/why/source/consent record at all -- it never
    reaches UIExecutor.execute_intent(), the chokepoint that covers every
    Intent-routed action. Covered here via AgentCore.mcp_audit, which
    reuses audit_trail.py's mechanism (and its exact two-tier failure
    model) without pretending an MCP tool is a GUI platform. See
    AgentCore/mcp_audit.py for the ordering argument (two records:
    "attempted" before the wire, outcome after) and the pairing
    limitation.

    Field values, chosen deliberately -- none of these are defaults:

    - what_adapter="rhinal_mcp". Not a platform_adapters/ registry key,
      and deliberately not shaped like one: no `rhinal` adapter exists
      or should exist (checked). A compliance reader must not read this
      record as "a GUI adapter drove a window"; it was an MCP tool call
      to an external service.
    - what_action="rhinal_capture". The actual MCP tool name as
      registered in RHINAL's mcp-server/src/index.ts, so the record names
      something externally verifiable rather than a JARVIS-side
      paraphrase.
    - what_target="rhinal_vault". The destination of the write -- the
      physician's external vault. Deliberately NOT the captured text:
      that content already appears once in `why` (below), and copying
      clinical-adjacent content into a second field of the same record
      buys nothing and doubles the exposure.
    - why=text, the physician's actual spoken words for this turn. Same
      choice UIExecutor makes (it passes Intent.source_text), and the
      same honest reasoning: this system has no model of intent beyond
      what was said, so the closest true answer to "why" is the
      utterance. Note the consequence, inherited from the existing
      convention rather than introduced here: for "remember that X", the
      utterance contains X, so the captured content does land in the
      audit log. That is a property of the DEC-002 record shape (which
      already logs dictated message bodies for send_message), not
      something this branch can decide unilaterally -- flagged, not
      silently accepted.
    - source="voice". Not the emit_clinical_action() default taken by
      omission -- passed explicitly because it is checkable here and
      happens to be true: this function is reached only from
      _conversation_loop, whose only input is self._stt.listen_once(),
      i.e. the microphone. If a typed/remote channel is ever routed here
      (Stage 1c's WhatsApp/Telegram inbound), this argument is the one
      line that must change, and it is visible rather than implicit.
    - who: not passed -- emit_clinical_action() fills it with
      getpass.getuser(). What it can honestly mean today: the OS account
      that ran JARVIS on this machine. What it cannot mean: a verified
      physician identity. There is no per-physician login, no ABDM/ABHA
      identity, and nothing here proves the person who spoke is the
      account owner. Additionally specific to this path: the *vault side*
      attributes the write to whoever owns the rhk_ key in
      RHINAL_API_KEY, which need not be the same principal as the OS
      user -- so `who` is "the local account that initiated it", not
      "the account the external system will show".
    - consent: fixed at "direct_user_action" by emit_clinical_action(),
      and literally true here -- the physician said the words that
      triggered it. No ambient capture path exists.
    """
    if not capture_text:
        # Nothing is sent and nothing external happens, so there is no
        # write to audit -- this is a clarification prompt, not an
        # action. Auditing it would put non-events in a log whose value
        # depends on every line being a real action.
        return "I didn't catch what you wanted me to remember -- try 'remember that ...' with the thought included."

    from AgentCore.mcp_audit import audited_mcp_write
    from AgentCore.rhinal_mcp_client import RhinalCallError, RhinalConfigError, RhinalMCPClient

    audited = audited_mcp_write(
        what_adapter="rhinal_mcp",
        what_action="rhinal_capture",
        what_target="rhinal_vault",
        why=text,
        source="voice",
        call=lambda: RhinalMCPClient().capture(capture_text),
    )

    if audited.blocked:
        # Tier-1 audit failure: the vault write did not happen. Say so.
        boundary_ledger.record(boundary_ledger.REFUSED, utterance=text, intent="rhinal",
                               action="rhinal_capture", reason_code="rhinal_write_blocked")
        return audited.blocked_reason

    if audited.ok:
        rhinal_result = audited.value
        # rhinal_capture always completes the full classify -> distill ->
        # save pipeline and saves unconditionally once it gets this far
        # (verified against RHINAL's own mcp-server/src/tools.ts:
        # vaultWorthy/worthinessReason are informational, not a save/skip
        # gate in this MCP tool -- the "worthiness gate" the code comment
        # there refers to is the web app's own UI behavior, not
        # replicated here). Report the save as fact, the worthiness read
        # as a note.
        response = "Saved that to your Rhinal vault."
        if rhinal_result.get("vaultWorthy") is False:
            reason = rhinal_result.get("worthinessReason")
            response += f" (Rhinal's classifier flagged it as borderline{': ' + reason if reason else ''}, but saved it anyway.)"
    elif isinstance(audited.error, StaysHere):
        response = str(audited.error)
        boundary_ledger.record(boundary_ledger.REFUSED, utterance=text, intent="rhinal",
                               action="rhinal_capture", reason_code="patient_stays_here")
    elif isinstance(audited.error, RhinalConfigError):
        response = str(audited.error)
        boundary_ledger.record(boundary_ledger.FAILED, utterance=text, intent="rhinal",
                               action="rhinal_capture", reason_code="rhinal_not_configured")
    elif isinstance(audited.error, RhinalCallError):
        response = f"Couldn't reach Rhinal to save that: {audited.error}"
        boundary_ledger.record(boundary_ledger.FAILED, utterance=text, intent="rhinal",
                               action="rhinal_capture", reason_code="rhinal_unreachable")
    else:
        # Neither known Rhinal error type. Never report success for
        # something that raised -- surface it honestly instead of
        # letting an unexpected exception type fall through as a save.
        response = f"Something went wrong saving that to Rhinal: {audited.error}"
        boundary_ledger.record(boundary_ledger.FAILED, utterance=text, intent="rhinal",
                               action="rhinal_capture", reason_code="rhinal_error")

    if audited.audit_warning:
        # Tier-2: the write happened (or genuinely failed) either way;
        # the audit problem is spoken, never swallowed into a log.
        response = f"{response} {audited.audit_warning}"

    return response


# RHINAL 13-tool wiring phase: handler names IntentRouter routes to for the
# 12 tools other than rhinal_capture (rhinal_attach_file is a named hard
# stop and has neither a client method nor a handler). Read-only tools call
# RhinalMCPClient directly -- no audit wrapping, matching mcp_audit.py's own
# scope ("non-GUI MCP *writes*"); a vault read has no external side effect
# to record. Write-capable tools go through audited_mcp_write(), reusing
# D16's mechanism exactly as its own module docstring recommended for "the
# eleven other verified-live RHINAL tools" -- now built rather than just
# invited.
_RHINAL_WRITE_CAPABLE_HANDLERS = frozenset({
    "rhinal_decision_log", "rhinal_idea_to_spec", "rhinal_tag_prediction",
    "rhinal_resolve_prediction", "rhinal_start_case",
})
_RHINAL_READ_ONLY_HANDLERS = frozenset({
    "rhinal_recall", "rhinal_ask_vault", "rhinal_classify_worthiness",
    "rhinal_confront", "rhinal_get_calibration_score", "rhinal_get_case_graph",
    "rhinal_check_contradiction",
})
RHINAL_OTHER_HANDLERS = _RHINAL_WRITE_CAPABLE_HANDLERS | _RHINAL_READ_ONLY_HANDLERS


def _summarize_rhinal_sources(sources) -> str:
    """Shared by recall/ask_vault: RHINAL's own tool description says the
    calling agent is expected to synthesize an answer from the cited
    sources (there is no server-side synthesis route to call instead --
    confirmed reading tools.ts). No LLM synthesis step exists in this
    dispatch layer and adding one is a real feature, not implied by wiring
    the tool -- so this reports the citation count and the strongest match's
    own summary, honestly, rather than fabricating a synthesized answer."""
    if not sources:
        return "I didn't find anything in your vault about that."
    top = sources[0]
    summary = top.get("summary") or top.get("source_quotes") or "(no summary)"
    plural = "" if len(sources) == 1 else f" ({len(sources)} sources found)"
    return f"Closest match from your vault{plural}: {summary}"


def handle_rhinal_other(handler: str, text: str, entities: Dict[str, Any]) -> str:
    """
    Dispatch for the 12 RHINAL tools other than rhinal_capture. Same
    "real callable, not inline elif-chain code" extraction rationale as
    handle_rhinal_capture -- and the same reason it matters more here:
    five of these are external writes into the physician's Rhinal vault
    or a tracked prediction/case, and a test that mirrors this branch's
    logic instead of calling it can pass while the real branch is broken.

    Every RhinalMCPClient method called below was written against a real
    read of RHINAL's mcp-server/src/{index,tools}.ts (see
    AgentCore/rhinal_mcp_client.py's own comment block), and every read-
    only tool plus check_contradiction was called live at least once
    against the real deployed backend before this dispatch code was
    written -- see the execution log's RHINAL 13-tool wiring entry.
    """
    from AgentCore.rhinal_mcp_client import RhinalCallError, RhinalConfigError, RhinalMCPClient

    # Lazy, not constructed until a call is actually about to be made --
    # matching handle_rhinal_capture's behavior of never touching the
    # client for an empty-input clarification prompt (RhinalMCPClient()
    # itself does no I/O, but the empty-input branches below are meant to
    # be genuine no-ops, and tests pin that with assert_not_called()).
    _client_holder: list = []

    def client() -> RhinalMCPClient:
        if not _client_holder:
            _client_holder.append(RhinalMCPClient())
        return _client_holder[0]

    def call_read_only(fn, missing_msg: str) -> str:
        try:
            return fn()
        except StaysHere as e:
            boundary_ledger.record(boundary_ledger.REFUSED, utterance=text, intent="rhinal", action=handler,
                                   reason_code="patient_stays_here")
            return str(e)
        except RhinalConfigError as e:
            boundary_ledger.record(boundary_ledger.FAILED, utterance=text, intent="rhinal", action=handler,
                                   reason_code="rhinal_not_configured")
            return str(e)
        except RhinalCallError as e:
            boundary_ledger.record(boundary_ledger.FAILED, utterance=text, intent="rhinal", action=handler,
                                   reason_code="rhinal_unreachable")
            return f"Couldn't reach Rhinal: {e}"

    if handler == "rhinal_recall":
        query = entities.get("rhinal_text", "")
        if not query:
            return "What would you like me to recall from your vault?"
        def do():
            result = client().recall(query)
            return _summarize_rhinal_sources(result.get("sources") or [])
        return call_read_only(do, "")

    if handler == "rhinal_ask_vault":
        question = entities.get("rhinal_text", "")
        if not question:
            return "What would you like to ask your vault?"
        def do():
            result = client().ask_vault(question)
            return _summarize_rhinal_sources(result.get("sources") or [])
        return call_read_only(do, "")

    if handler == "rhinal_classify_worthiness":
        content = entities.get("rhinal_text", "")
        if not content:
            return "What would you like me to check?"
        def do():
            result = client().classify_worthiness(content)
            worthy = result.get("vaultWorthy")
            reason = result.get("reason")
            verdict = "worth saving" if worthy else "probably not worth saving"
            return f"That looks {verdict}." + (f" ({reason})" if reason else "")
        return call_read_only(do, "")

    if handler == "rhinal_confront":
        outline = entities.get("rhinal_text", "")
        if not outline:
            return "What's your understanding that you want checked against your vault?"
        def do():
            result = client().confront(outline)
            if result.get("noResults"):
                return "I didn't find anything relevant in your vault to confront that against."
            n_correct = len(result.get("correct") or [])
            n_missed = len(result.get("missed") or [])
            n_contradicts = len(result.get("contradicts") or [])
            n_unverified = len(result.get("unverified") or [])
            parts = []
            if n_correct:
                parts.append(f"{n_correct} confirmed")
            if n_missed:
                parts.append(f"{n_missed} you missed")
            if n_contradicts:
                parts.append(f"{n_contradicts} contradicting your vault")
            if n_unverified:
                parts.append(f"{n_unverified} unverified")
            return "Checked against your vault: " + ", ".join(parts) + "." if parts else "No differences found."
        return call_read_only(do, "")

    if handler == "rhinal_get_calibration_score":
        def do():
            score = client().get_calibration_score()
            if not score:
                return "You don't have any calibration data yet -- tag a prediction first."
            return (
                f"Your calibration score is {score.get('calibrationScore')}, from "
                f"{score.get('resolvedPredictions')} of {score.get('totalPredictions')} "
                f"tracked predictions resolved."
            )
        return call_read_only(do, "")

    if handler == "rhinal_get_case_graph":
        case_id = entities.get("rhinal_text") or None
        def do():
            result = client().get_case_graph(case_id=case_id)
            if case_id:
                if not result:
                    return "I couldn't find that case."
                title = result.get("title", "(untitled)")
                return f"Case '{title}': {result.get('nodeCount', 0)} nodes, {result.get('edgeCount', 0)} edges."
            cases = result or []
            if not cases:
                return "You don't have any case graphs yet."
            names = ", ".join(c.get("title", "(untitled)") for c in cases[:5])
            more = f" and {len(cases) - 5} more" if len(cases) > 5 else ""
            return f"You have {len(cases)} case graph(s): {names}{more}."
        return call_read_only(do, "")

    if handler == "rhinal_check_contradiction":
        notion_id = entities.get("notion_id", "")
        def do():
            result = client().check_contradiction(notion_id)
            contradictions = result.get("contradictions") or []
            if not contradictions:
                return "No contradictions found for that record."
            return f"Found {len(contradictions)} contradiction(s) for that record."
        return call_read_only(do, "")

    # --- Write-capable tools: audited_mcp_write(), same field-value
    # reasoning as handle_rhinal_capture's docstring (why=text, source=
    # "voice", who left to emit_clinical_action()'s getpass.getuser()
    # default) -- not re-derived per tool, since none of that reasoning is
    # tool-specific.
    from AgentCore.mcp_audit import audited_mcp_write

    if handler == "rhinal_decision_log":
        content = entities.get("rhinal_text", "")
        if not content:
            return "I didn't catch the decision -- try 'log this decision: ...' with the decision included."
        audited = audited_mcp_write(
            what_adapter="rhinal_mcp", what_action="rhinal_decision_log",
            what_target="rhinal_vault", why=text, source="voice",
            call=lambda: client().decision_log(content),
        )
        return _rhinal_write_response(audited, "Logged that decision to your Rhinal vault.", action="rhinal_decision_log", text=text)

    if handler == "rhinal_idea_to_spec":
        content = entities.get("rhinal_text", "")
        if not content:
            return "I didn't catch the idea -- try 'turn this into a spec: ...' with the idea included."
        audited = audited_mcp_write(
            what_adapter="rhinal_mcp", what_action="rhinal_idea_to_spec",
            what_target="rhinal_vault", why=text, source="voice",
            call=lambda: client().idea_to_spec(content),
        )
        return _rhinal_write_response(audited, "Turned that into a spec in your Rhinal vault.", action="rhinal_idea_to_spec", text=text)

    if handler == "rhinal_start_case":
        title = entities.get("rhinal_text", "")
        if not title:
            return "What should I call the new case?"
        audited = audited_mcp_write(
            what_adapter="rhinal_mcp", what_action="rhinal_start_case",
            what_target="rhinal_vault", why=text, source="voice",
            call=lambda: client().start_case(title),
        )
        return _rhinal_write_response(audited, f"Started a new case: {title}.", action="rhinal_start_case", text=text)

    if handler == "rhinal_tag_prediction":
        notion_id = entities.get("notion_id", "")
        confidence = entities.get("confidence")
        audited = audited_mcp_write(
            what_adapter="rhinal_mcp", what_action="rhinal_tag_prediction",
            what_target="rhinal_vault", why=text, source="voice",
            call=lambda: client().tag_prediction(notion_id, confidence),
        )
        return _rhinal_write_response(audited, f"Tagged that record as a prediction at {confidence}% confidence.", action="rhinal_tag_prediction", text=text)

    if handler == "rhinal_resolve_prediction":
        notion_id = entities.get("notion_id", "")
        outcome = entities.get("outcome", "")
        audited = audited_mcp_write(
            what_adapter="rhinal_mcp", what_action="rhinal_resolve_prediction",
            what_target="rhinal_vault", why=text, source="voice",
            call=lambda: client().resolve_prediction(notion_id, outcome),
        )
        return _rhinal_write_response(audited, f"Resolved that prediction as {outcome}.", action="rhinal_resolve_prediction", text=text)

    # Unreachable if IntentRouter and RHINAL_OTHER_HANDLERS stay in sync --
    # fails loudly rather than silently returning a fabricated success for
    # a handler this function does not actually know how to dispatch.
    raise ValueError(f"handle_rhinal_other: no dispatch for handler {handler!r}")


def _rhinal_write_response(audited, success_message: str, action: str = "", text: str = "") -> str:
    """Shared response-building for the 5 write-capable RHINAL tools --
    same three-way branch (blocked / ok / config-vs-call error) as
    handle_rhinal_capture, factored out since it doesn't vary per tool."""
    from AgentCore.rhinal_mcp_client import RhinalCallError, RhinalConfigError

    if audited.blocked:
        response = audited.blocked_reason
        code, outcome = "rhinal_write_blocked", boundary_ledger.REFUSED
    elif audited.ok:
        response = success_message
        code, outcome = "", ""
    elif isinstance(audited.error, StaysHere):
        response = str(audited.error)
        code, outcome = "patient_stays_here", boundary_ledger.REFUSED
    elif isinstance(audited.error, RhinalConfigError):
        response = str(audited.error)
        code, outcome = "rhinal_not_configured", boundary_ledger.FAILED
    elif isinstance(audited.error, RhinalCallError):
        response = f"Couldn't reach Rhinal: {audited.error}"
        code, outcome = "rhinal_unreachable", boundary_ledger.FAILED
    else:
        response = f"Something went wrong: {audited.error}"
        code, outcome = "rhinal_error", boundary_ledger.FAILED
    if outcome:
        boundary_ledger.record(outcome, utterance=text, intent="rhinal", action=action, reason_code=code)

    if audited.audit_warning:
        response = f"{response} {audited.audit_warning}"
    return response


_NEGATIVE_WORDS = ("no", "nope", "don't", "do not", "cancel", "nevermind", "never mind", "stop")

# Onboarding re-trigger and on-demand availability re-scan phrases.
# Matched as plain substrings against the lowercased turn, same style as
# goodbye_phrases -- checked before normal intent classification since
# these are service-level commands, not platform actions.
RUN_SETUP_PHRASES = ("run setup again", "run setup", "redo setup", "start setup")
RESCAN_PHRASES = ("check what's installed", "check whats installed", "scan for new apps", "rescan apps", "rescan for apps")


def _ledger(outcome: str, text: str, intent: str, platform: str = "", action: str = "", reason_code: str = "") -> None:
    """Boundary Ledger entry for a job that did not get done (S05-E3).
    Results from UIExecutor are recorded there, not here, so nothing is
    counted twice. Never raises."""
    boundary_ledger.record(outcome, utterance=text, intent=intent, platform=platform,
                           action=action, reason_code=reason_code)


def _told(result) -> str:
    """An action's result as JARVIS says it. Keeping a patient's words here is no failure."""
    as_it_is = (*stays_here.SENTENCES, *halt.SENTENCES)
    return result.message if result.success or result.message in as_it_is else f"Failed: {result.message}"


def _skill_failed(said: str, name: str, result) -> None:
    stays = getattr(result, "text", "") in stays_here.SENTENCES
    _ledger(boundary_ledger.REFUSED if stays else boundary_ledger.FAILED, said, "skill", action=name,
            reason_code="patient_stays_here" if stays else "status:stopped" if getattr(result, "text", "") in halt.SENTENCES else "skill_failed")


def _is_affirmative(text: str) -> bool:
    """Only a reply that is a yes and nothing else; the ears use the same rule."""
    from WakeService.answers import is_yes
    return is_yes(text)


def _is_negative(text: str) -> bool:
    lower = text.lower().strip()
    return any(lower == w or lower.startswith(w + " ") or lower.startswith(w + ",") for w in _NEGATIVE_WORDS)


@dataclass
class PendingResume:
    """Phase 2g: multi-turn state between a CAPTCHA/login-wall block and
    the physician completing it manually. Unlike PendingInstall, the
    NEXT turn is not assumed to be an answer to this -- only an explicit
    "continue"-style affirmative consumes it; anything else falls
    through to normal handling so other commands/questions still work
    while a browser sits blocked, and the pending state just stays alive
    until the physician is actually ready (bounded by the conversation
    loop's existing silence-timeout, so this can never truly hang
    forever)."""
    original_text: str
    reason: str


# Paths

# Paths


# ============================================================
# STATE MACHINE FOR PERSISTENT WAKE MODE
# ============================================================

class JarvisState(Enum):
    """JARVIS operational states."""
    SLEEP = "sleep"           # Listening for wake word only
    WAKE = "wake"             # Wake detected, acknowledging
    LISTEN = "listen"         # Listening for user input
    THINK = "think"           # Processing with LLM
    SPEAK = "speak"           # Speaking response
    ACTIVE = "active"         # Legacy: Listening for command
    EXECUTION = "execution"   # Executing command
    SHUTDOWN = "shutdown"     # Shutting down


class PersistentWakeService:
    """
    Persistent Wake System with Conversational Intelligence.
    
    Modes:
    - Normal: SLEEP → WAKE → ACTIVE → EXECUTION → SLEEP
    - Convo:  SLEEP → WAKE → LISTEN → THINK → SPEAK → LISTEN (loop)
    
    All FREE, offline, CPU-safe.
    """
    
    # Timeouts
    COMMAND_TIMEOUT = 15.0  # Seconds to wait for command after wake
    SILENCE_TIMEOUT = 30.0  # Seconds of silence before sleep
    
    def __init__(self, conversation_mode: bool = False, force_setup: bool = False):
        self.state = JarvisState.SLEEP
        self._running = False
        self._conversation_mode = conversation_mode
        self._force_setup = force_setup  # --setup CLI flag: re-run onboarding even if already done
        self._state_lock = threading.Lock()
        self._wake_detector = None
        self._stt = None
        # Wake-thread concurrency fix: WakeDetector's callback used to be
        # the FULL wake-handling chain (_on_wake_detected -> ...
        # -> _return_to_sleep() -> wake_detector.start() again), all
        # running synchronously ON WakeDetector's own listening thread --
        # so _return_to_sleep() could restart listening (a new thread)
        # before the original thread had unwound and closed its own mic
        # stream, and a plain non-blocking stop() couldn't fix that
        # because it was being called FROM inside that same thread's call
        # stack (joining yourself from yourself deadlocks). The callback
        # given to WakeDetector is now just this Event -- signal only, no
        # I/O, safe to run on the listening thread. The actual handling
        # (_handle_wake_detected, stop/restart included) runs on the main
        # thread's own loop in start(), genuinely outside the listening
        # thread's call stack, so WakeDetector.stop()'s real join() (see
        # wake_detector.py) can never be asked to join its own caller.
        self._wake_event = threading.Event()

        # Sprint 6: Conversation components
        self._llm = None
        self._tts = None
        self._router = None
        self._cpu_guard = None
        self._conversation = None
        self._last_activity = time.time()
        self._pending_install = None  # Phase 2c: AgentCore.resolution_gate.PendingInstall
        self._pending_resume = None  # Phase 2g: PendingResume (CAPTCHA/login-wall)
        self._pending_level6_apply = None  # Phase D: AgentCore.level6.orchestrator.PendingLevel6Apply
        self._availability_rescanner = None  # periodic AvailabilityChecker refresh, see onboarding.py
        self._reminder_scheduler = None  # speaks due reminders/alarms, see AgentCore/skills/reminders.py
        self._speak_lock = threading.Lock()  # reminders speak from their own thread; never talk over a reply

        self._remote = None  # the owner's phone, see AgentCore/remote
        self._remote_jobs, self._remote_lock = queue.Queue(), threading.Lock()
        self._phone = None  # the JARVIS app on the owner's phone, see AgentCore/phone_link
        self._last_said = ""

        # Learning System (Sprint 8)
        self._learning = None

    def start(self):
        """Start the persistent wake service."""
        self._running = True

        # Initialize components
        if not self._initialize():
            print("[Service] Failed to initialize. Falling back to normal mode.")
            return False

        # First-run onboarding: once, ever, unless explicitly
        # re-triggered (--setup, or "run setup again" mid-session --
        # see the conversation loop below). The full walkthrough (banner,
        # visible scan, explanation) still only runs once -- what changed
        # is the compact status box below, which now runs every launch,
        # first-run included, replacing the old bare "=..." banner.
        from onboarding import is_first_run, run_onboarding
        if self._force_setup or is_first_run():
            run_onboarding(speak_fn=self._speak)
            self._force_setup = False

        # Transition to sleep mode
        self._set_state(JarvisState.SLEEP)

        # Start wake word detection
        self._start_wake_detection()

        # Periodic AvailabilityChecker re-scan -- closes Phase 2c's
        # "refresh at startup only" staleness gap. Configurable interval
        # (JARVIS_AVAILABILITY_RESCAN_INTERVAL_S env var), not hardcoded.
        from onboarding import PeriodicAvailabilityRescanner
        self._availability_rescanner = PeriodicAvailabilityRescanner()
        self._availability_rescanner.start()

        # v3.24: reminders and alarms set by voice are spoken when due.
        try:
            # Voice only while asleep (review F5): never over a reply, never
            # while the mic is taking a command. The Windows toast shows at
            # once (F7), so a muted or unattended PC still shows it.
            from AgentCore.skills.reminders import ReminderScheduler
            from Alert import Alert
            self._reminder_scheduler = ReminderScheduler(
                speak_fn=self._speak,
                can_speak=lambda: self.state == JarvisState.SLEEP,
                notify_fn=Alert,
            )
            self._reminder_scheduler.start()
        except Exception as e:
            print(f"[Service] Reminder scheduler failed to start: {e}")

        self._start_remote()
        self._start_phone()

        # Terminal identity -- orb + status box, every launch (§3.8).
        # Static frame only (~13ms): with import time already ~16s against
        # a <3s target, animating on every launch isn't defensible. The
        # full play() animation stays reserved for first-run onboarding
        # only, per the standing design decision -- not wired here, a
        # separate, smaller follow-up if it's ever picked up.
        from jarvis_orb import render_frame
        print(render_frame(0.6, 0.3))

        # Compact status box -- every launch (first run included, as the
        # standing header the full walkthrough above hands off to).
        from onboarding import render_status_box
        llm_model = self._llm.model if self._llm else None
        llm_ready = bool(self._llm and self._llm.is_available())
        wake_active = bool(self._wake_detector and self._wake_detector.is_listening)
        print(render_status_box(wake_active=wake_active, llm_model=llm_model, llm_ready=llm_ready))

        # Speak greeting
        self._speak("JARVIS online. Say Jarvis to wake me.")

        print("[Service] Listening for 'Jarvis'...")
        print("[Service] Press Ctrl+C to stop")

        # Main service loop. Waits on _wake_event rather than a bare
        # sleep -- when WakeDetector's listening thread signals it (see
        # _signal_wake_detected), the actual handling runs HERE, on this
        # thread, not on the listening thread that raised it. This is
        # the decoupling the wake-thread concurrency fix depends on: by
        # the time _handle_wake_detected() reaches _stop_wake_detection(),
        # the caller is this thread, genuinely outside WakeDetector's own
        # call stack, so its blocking stop() can safely join it.
        try:
            while self._running:
                self._wait_for_work()
        except KeyboardInterrupt:
            print("\n[Service] Interrupted by user")

        self.stop()
        return True
    
    def _wait_for_work(self) -> None:
        try:
            if self._wake_event.wait(timeout=0.5):
                self._wake_event.clear()
                self._handle_wake_detected()
            self._do_remote_job()
            self._open_what_is_due()
        except halt.Stopped:  # it should have been caught where the work is; JARVIS itself goes on
            self._speak(halt.STOPPED)
            self._drop_questions(waiting_too=True)
            if self.state != JarvisState.SLEEP:
                self._return_to_sleep()

    # -- from the owner's phone (AgentCore/remote, off by default) -------------
    def _start_remote(self) -> None:
        from AgentCore.remote import telegram
        if not telegram.enabled():
            return
        key = telegram.token()
        if not key:
            print("[Remote] is switched on but not set up. Run: python -m AgentCore.remote.setup")
            return
        try:
            from AgentCore.remote.gate import Gate
            from AgentCore.remote.login import Login
            action, skill, record = self._for_a_phone()
            gate = Gate(Login(), self._router, action, skill, record=record)
            self._remote = telegram.Telegram(gate, key)
            self._remote.start()
            print("[Remote] listening for the paired phone.")
        except Exception as e:
            print(f"[Remote] did not start: {type(e).__name__}")

    def _for_a_phone(self):
        """How an app action and a skill run when a phone asked, and how it is written down."""
        from AgentCore.audit_trail import asked_by
        from AgentCore.skills.base import audit_skill

        def action(intent):
            if not getattr(self, "_odav", None):
                return False, False, ""
            r = self._odav.run_intent(intent)
            return r.success and not r.blocked, r.verified is True, r.message

        def skill(text):
            r = self._router.skills.run(text)
            return r.ok and r.confirm is None, r.verified is True, r.not_done or r.text

        def record(what, why, ok):
            with asked_by("phone"):
                audit_skill("remote", what, "", why, ok=ok)
        return lambda i: self._at_the_pc(lambda: action(i)), lambda t: self._at_the_pc(lambda: skill(t)), record

    # -- the JARVIS app on the owner's phone (AgentCore/phone_link) -------------
    def _start_phone(self) -> None:
        """Listens in the Wi-Fi only if a phone was paired; "pair my phone" begins it."""
        try:
            from AgentCore.phone_link.companion import Companion
            action, skill, record = self._for_a_phone()

            def tell(text):
                from Alert import Alert
                Alert(text)
                if self.state == JarvisState.SLEEP:
                    self._speak(text)
            self._phone = Companion(self._router, action, skill, record, tell, free=lambda: self.state == JarvisState.SLEEP)
            self._stt.elsewhere = self._phone.door.reply
        except Exception as e:  # JARVIS works without a phone
            print(f"[Phone] did not start: {type(e).__name__}: {e}")

    def _hear_answer(self, here: bool, timeout: float = 8.0) -> str:
        """The answer to what JARVIS just asked, by voice or, if `here`, by the paired phone,
        which then gets a minute."""
        phone = getattr(self, "_phone", None)
        if phone is None:
            return self._stt.listen_once(timeout=timeout, answer=True) or ""
        from AgentCore.phone_link.door import ANSWER_WITHIN
        phone.door.ask(getattr(self, "_last_said", ""), here)
        try:
            return self._stt.listen_once(timeout=ANSWER_WITHIN if phone.here() else timeout, answer=True) or ""
        finally:
            phone.door.asked()

    def _tell_phone(self, what: str, *said) -> None:
        """Nothing about the phone may ever stop JARVIS's own work."""
        phone = getattr(self, "_phone", None)
        if phone is None:
            return
        try:
            getattr(phone.door, what)(*said)
        except Exception as e:
            print(f"[Phone] {type(e).__name__}")

    def _at_the_pc(self, do, wait: float = 45.0):
        """Runs `do` on JARVIS's own thread, between conversations, so a phone never
        acts while someone at the PC is talking. Raises Busy, and then it never runs."""
        from AgentCore.remote.gate import Busy
        job = {"do": do, "ready": threading.Event(), "state": "waiting"}
        self._remote_jobs.put(job)
        if not job["ready"].wait(wait):
            with self._remote_lock:
                if job["state"] == "waiting":
                    job["state"] = "dropped"
                    raise Busy()
            job["ready"].wait(60)
        if "error" in job:
            raise job["error"]
        return job.get("answer", (False, False, ""))

    def _open_what_is_due(self) -> None:
        """"Open WhatsApp every day at 9 am" (AgentCore/skills/schedule.py). Here,
        because this thread is free only while nobody is talking to JARVIS."""
        if time.time() - getattr(self, "_looked_at_schedule", 0) < 15:
            return
        self._looked_at_schedule = time.time()
        from datetime import datetime
        from AgentCore.intent import Intent
        from AgentCore.audit_trail import asked_by
        from AgentCore.skills import schedule
        if self._someone_is_typing():
            return  # a window that opens now would take the next keys
        try:
            due = schedule.take_due(datetime.now())
        except Exception as e:  # nothing about a plan may stop JARVIS itself
            print(f"[Schedule] {type(e).__name__}: can't be used, so nothing is opened")
            return
        for item in due:
            app = item["app"]
            if item["late"]:
                self._speak(f"I didn't open {app} at its time, because I wasn't running or was busy.")
                continue
            if not getattr(self, "_odav", None):
                self._speak(f"I couldn't open {app}: the action engine didn't load.")
                continue
            with asked_by("schedule"), halt.job(new=True):
                r = self._odav.run_intent(Intent(adapter=item["adapter"], action="open_app", target=app, message="", source_text=f"open {app}"))
            self._speak(f"As planned: {r.message}")

    @staticmethod
    def _someone_is_typing() -> bool:
        from platform_adapters.verify import idle_seconds
        quiet = idle_seconds()
        return quiet is not None and quiet < 10

    def _do_remote_job(self) -> None:
        if not self._remote_jobs.empty() and self._someone_is_typing():
            return  # it waits; after 45 seconds the phone is told so
        try:
            job = self._remote_jobs.get_nowait()
        except queue.Empty:
            return
        with self._remote_lock:
            if job["state"] == "dropped":
                return
            job["state"] = "running"
        from AgentCore.audit_trail import asked_by
        try:
            with asked_by("phone"), halt.job(new=True):
                job["answer"] = job["do"]()
        except halt.Stopped:
            job["answer"] = (False, False, halt.STOPPED)
        except Exception as e:
            job["error"] = e
        finally:
            job["ready"].set()

    def _initialize(self) -> bool:
        """Initialize wake detector and conversation components."""
        try:
            from WakeService.wake_detector import WakeDetector
            from WakeService.local_stt import LocalSTT
            
            self._wake_detector = WakeDetector(callback=self._signal_wake_detected)
            self._stt = LocalSTT()
            halt.get_ready(self._hush, model=getattr(self._wake_detector, "_model", None))
            from AgentCore import vocabulary
            vocabulary.refresh_in_background()  # only if the person allowed it once and for all
            from AgentCore import agent_loop
            # Windows can need many seconds for its list of apps; not while someone waits.
            threading.Thread(target=agent_loop._start_apps, name="jarvis-start-menu", daemon=True).start()

            print("[Service] Core components initialized")
            
            # Sprint 6: conversation components. Phase 5b: every mode needs
            # them -- there is no other brain to fall back to any more.
            return self._initialize_conversation()
            
        except ImportError as e:
            print(f"[Service] Import error: {e}")
            return False
        except Exception as e:
            print(f"[Service] Init error: {e}")
            return False
    
    def _set_state(self, new_state: JarvisState):
        """Transition to new state."""
        with self._state_lock:
            old_state = self.state
            self.state = new_state
            print(f"[State] {old_state.value} → {new_state.value}")
        halt.busy(new_state in (JarvisState.THINK, JarvisState.SPEAK, JarvisState.EXECUTION))
        self._tell_phone("state", new_state.value)
    
    def _start_wake_detection(self):
        """Start listening for wake word."""
        if self._wake_detector:
            self._wake_detector.start()
    
    def _stop_wake_detection(self):
        """Stop wake word detection."""
        if self._wake_detector:
            self._wake_detector.stop()
    
    def _signal_wake_detected(self):
        """
        WakeDetector's actual callback -- runs ON its listening thread,
        so this must stay exactly this cheap: set an Event and return.
        No state check here (deliberately): the state check belongs to
        the handler that actually acts on it, and duplicating it here
        would just be two copies of the same rule to keep in sync. If
        the service is not in SLEEP when this fires, _handle_wake_detected
        (running on the main thread, not this one) is what decides to
        ignore it. Setting an already-set Event is a harmless no-op.
        """
        self._wake_event.set()

    def _handle_wake_detected(self):
        """
        The real wake-handling chain. Called from start()'s main loop
        after _wake_event fires -- i.e. from the main thread, never from
        WakeDetector's own listening thread. That is what makes
        _stop_wake_detection() below safe to block: WakeDetector.stop()
        joins its listening thread, and the thread calling stop() here is
        provably a different one.
        """
        if self.state != JarvisState.SLEEP:
            return  # Ignore if not in sleep mode

        print("[Service] Wake word detected!")
        
        # Transition to WAKE state
        self._set_state(JarvisState.WAKE)
        
        # Stop wake detection to free mic
        self._stop_wake_detection()
        
        # Acknowledge
        self._speak("Yes?")
        
        # Both modes use the same turn handling (Phase 5b). --service only
        # differs in stopping after one command instead of conversing.
        self._set_state(JarvisState.LISTEN)
        self._conversation_loop(single_command=not self._conversation_mode)
    
    def _handle_install_confirmation(self, text: str) -> str:
        """Phase 2c: handle the user's reply to "want me to install it?".
        Always clears self._pending_install and returns a distinct,
        honest message -- confirm+install+retry, decline, or no winget
        match. Never auto-installs; an ambiguous reply is treated the
        same as a decline (never install without a clear yes)."""
        pending = self._pending_install
        self._pending_install = None
        from onboarding import clear_pending_state
        clear_pending_state()

        if not _is_affirmative(text):
            return f"Okay, I won't install {pending.platform_display_name}."

        if pending.winget_id is None:
            return (
                f"I can't find {pending.platform_display_name} in the Windows "
                f"package manager -- you'll need to install it manually."
            )

        package_id, source = pending.winget_id
        print(f"[Install] Installing {pending.platform_display_name} ({package_id} via {source})...")
        from platform_adapters.winget_installer import install as winget_install
        result = winget_install(package_id, source)

        if not result.ok:
            return f"Couldn't install {pending.platform_display_name}: {result.message}"

        # Refresh availability so the retry below sees it as installed.
        from AgentCore.resolution_gate import _get_default_availability_checker
        _get_default_availability_checker().refresh()

        # Retry the original command now that the app is installed.
        again = self._router.classify(pending.original_text) if getattr(self, "_router", None) else None
        if again is not None and again.handler == "ask_to_play":
            return f"Installed {pending.platform_display_name}. {self._ask_to_play(again, pending.original_text)}"
        if hasattr(self, '_odav') and self._odav:
            retry_result = self._odav.execute(pending.original_text)
            retry_msg = _told(retry_result)
            return f"Installed {pending.platform_display_name}. {retry_msg}"

        return f"Installed {pending.platform_display_name}."

    def _run_plan(self, plan, auto: bool = False) -> str:
        """The agent at work. Unless `auto`, it starts after a yes and asks before
        each step that changes anything (AgentCore/agent_loop.py)."""
        from AgentCore import agent_loop
        from AgentCore.phone_link import door

        def say(text: str) -> None:
            self._set_state(JarvisState.SPEAK)
            print(f"[Agent] {text}")
            if not halt.asked():  # the closing sentence says where it stopped
                self._speak(text)

        def ask(question: str) -> bool:
            say(question)
            self._set_state(JarvisState.LISTEN)
            about = [plan.asking] if plan.asking is not None else [s for s in plan.steps if s.action_class in agent_loop.UNATTENDED_CLASSES]
            # Nobody can say yes on the phone to words that aren't shown there.
            reply = self._hear_answer(here=all(s.action_class in door.MAY_ANSWER for s in about) and (
                plan.asking is not None or all(s.action_class in door.MAY_SHOW for s in plan.steps)))
            self._last_activity = time.time()
            return _is_affirmative(reply)

        def do(step):
            self._set_state(JarvisState.EXECUTION)
            self._tell_phone("step", next(i for i, s in enumerate(plan.steps, 1) if s is step), len(plan.steps), step.text if step.action_class in door.MAY_SHOW else "")
            if step.intent is not None:
                if not getattr(self, "_odav", None):
                    return agent_loop.Done(False, False, "the action engine didn't load.")
                r = self._odav.run_intent(step.intent)
                self._remember_app(step.intent, r.success and not r.blocked)
                return agent_loop.Done(r.success and not r.blocked, r.verified, r.message)
            if step.tool == agent_loop.START_MENU:
                if not self._try_start_menu(step.text):
                    return agent_loop.Done(False, False, "I can't find that app any more.")
                return agent_loop.Done(self._start_menu_out.ok, self._start_menu_out.verified, self._start_menu_reply)
            r = self._router.skills.run(step.text)
            if getattr(r, "not_done", ""):  # an offer to be shown the button doesn't do this step
                _ledger(boundary_ledger.FAILED, step.text, "skill", action=step.tool, reason_code="skill_failed")
                return agent_loop.Done(False, False, r.not_done)
            if getattr(r, "confirm", None) is not None:  # the skill's own question comes on top
                if not ask(r.spoken()):
                    return agent_loop.Done(False, False, "you didn't say yes.")
                self._set_state(JarvisState.EXECUTION)
                r = after_yes(step.tool, step.text, r.confirm)
            if not r.ok and not r.recorded:
                _skill_failed(step.text, step.tool, r)
            return agent_loop.Done(r.ok, r.verified, r.spoken())

        def reason_to_ask(step) -> str:
            if step.tool != "adapter:text_editor.send_message":
                return ""
            look = getattr(self._odav.adapter("text_editor"), "reason_to_ask", None) if getattr(self, "_odav", None) else None
            try:
                return look() if look else ""
            except halt.Stopped:
                return ""  # the step itself won't start any more
            except Exception as e:
                return f"I couldn't look at the note first ({type(e).__name__})."
        with halt.job():  # Escape works in the plan's questions as well
            said = agent_loop.run(plan, do, ask, say, going=lambda: self._running and not halt.asked(), auto=auto, reason_to_ask=reason_to_ask)
        if plan.ok:
            ok = said.startswith("All ")
            shown = all(s.action_class in door.MAY_SHOW for s in plan.steps)
            self._tell_phone("done", said if ok or shown else "The job stopped before its end. Please look at the PC.", ok)
        if plan.ok and said.startswith("All "):  # done and seen, every step
            from AgentCore import jobs
            try:
                said += jobs.finished([s.text for s in plan.steps], self._router)
            except Exception as e:
                print(f"[Jobs] {type(e).__name__}")
        return said

    def _job_called(self, text: str) -> Optional[str]:
        """The orders of a job, if `text` is its name; else the text. None: asked, and the answer wasn't yes."""
        from AgentCore import followup, jobs
        try:
            known = jobs.Jobs()
            text = jobs.call_that(text)
            job = known.find(text)
            if job is None:
                near = None if followup.order(text, getattr(self, "_last_app", None)) else known.like(text)
                damaged = jobs.trouble()
                if damaged:
                    self._speak(damaged)
                if near is None or self._router.classify(text).handler not in ("llm", "action_platform_unknown"):
                    return text
                self._set_state(JarvisState.SPEAK)
                self._speak(f"Do you mean the job '{near.name}'? Say yes or no.")
                self._set_state(JarvisState.LISTEN)
                reply = self._stt.listen_once(timeout=8.0, answer=True) or ""
                self._last_activity = time.time()
                if not _is_affirmative(reply):
                    self._speak("Okay, I didn't do anything.")
                    return None
                job = near
        except Exception as e:  # no job is known then, and the words mean what they always did
            print(f"[Jobs] {type(e).__name__}")
            return text
        print(f"[Jobs] '{job.name}': {len(job.steps)} steps")
        return jobs.as_order(job.steps)

    def _tell_ear_trouble(self) -> None:
        """Once, after an answer: only the small ear is working, so more is misheard."""
        look = getattr(self._stt, "trouble", None)
        trouble = look() if callable(look) else ""
        if isinstance(trouble, str) and trouble:
            self._speak(trouble)

    def _offer_new_words(self) -> None:
        """The work is over (and there was some): if the medicine list is old, ask whether to connect to
        GitHub for the newest. Nothing connects without a yes (owner, 23 Dec 2026)."""
        from AgentCore import vocabulary
        try:
            if not self._running or not self._did_something or not vocabulary.should_ask(needed=getattr(self, "_name_missing", False)):
                return
            self._set_state(JarvisState.SPEAK)
            self._speak(f"One more thing. {vocabulary.age()} {vocabulary.QUESTION}")
            self._set_state(JarvisState.LISTEN)
            reply = self._stt.listen_once(timeout=8.0, answer=True) or ""
            yes = _is_affirmative(reply)
            vocabulary.asked(refused=bool(reply.strip()) and not yes)  # any other answer: not for a week
            self._name_missing = False
            if yes:
                self._speak("Thank you. One moment.")
                said = vocabulary.look_now()[1]
            else:
                said = "Okay, I didn't connect."
            self._set_state(JarvisState.SPEAK)
            self._speak(said)
        except Exception as e:
            print(f"[Words] couldn't ask: {type(e).__name__}: {e}")

    #: Skills whose words are the person's own; the rest are plain orders.
    #: "job_teach": its words are written down each time the job is called, unasked by then.
    _FREE_TEXT_SKILLS = ("reminders", "weather", "app_type", "opd_note", "job_teach")

    def _takes_free_text(self, text: str) -> Optional[bool]:
        """True: a name in it matters ("type ...", "remind me ..."). False: a plain
        order, understood ("open the calculator"). None: not understood."""
        from AgentCore import agent_loop, followup
        text = followup.order(text, getattr(self, "_last_app", None)) or text  # "type ..." after Notepad is a note
        if agent_loop.is_multi_step(text):  # judged step by step: "open notepad and type ..."
            steps = agent_loop.plan(text, self._router)
            if not steps.ok:
                return None
            return any(getattr(s.intent, "message", "") or s.tool.removeprefix("skill:") in self._FREE_TEXT_SKILLS for s in steps.steps)
        got = self._router.classify(text)
        if got.handler == "llm":
            return True if open_chat.is_on() else None
        if got.handler == "skill":
            return got.extracted_entities.get("skill") in self._FREE_TEXT_SKILLS
        action = got.extracted_entities.get("resolved_intent")
        return bool(action is not None and action.message) or got.handler == "rhinal_capture"

    def _words_matter(self, text: str, unsure) -> bool:
        """Is this doubt worth a question? Never for a plain order. For a sentence
        that isn't understood, only if it would be with the name put right."""
        try:
            now = self._takes_free_text(text)
            return bool(now if now is not None else self._takes_free_text(unsure.with_word(unsure.options[0])))
        except Exception:
            return False

    def _right_as_heard(self, text: str) -> bool:
        """None of the names JARVIS offered: then the words themselves may be right."""
        self._set_state(JarvisState.SPEAK)
        self._speak(f"Then is it right as I heard it: '{text}'? Say yes or no.")
        self._set_state(JarvisState.LISTEN)
        return _is_affirmative(self._stt.listen_once(timeout=8.0, answer=True) or "")

    def _settle_names(self, text: str, unsure) -> Optional[str]:
        """The sentence to act on, with every doubtful name chosen by the person.
        None: nothing is done."""
        refused, self._refused_names = getattr(self, "_refused_names", ()), ()
        if unsure.too_many and self._words_matter(text, unsure):
            _ledger(boundary_ledger.NOT_UNDERSTOOD, text, "speech", reason_code="unsure_of_many_names")
            self._speak(f"I'm not sure of {unsure.too_many} words in that sentence, so I didn't do anything. Please say it in shorter parts.")
            return None
        while unsure is not None:
            unsure = unsure.without(refused)  # said "none" a moment ago: don't ask the same again
            if unsure is None or not self._words_matter(text, unsure):
                return text
            self._set_state(JarvisState.SPEAK)
            self._speak(unsure.question())
            self._set_state(JarvisState.LISTEN)
            reply = self._stt.listen_once(timeout=8.0, answer=True) or ""
            chosen = unsure.answer(reply)
            if chosen:
                text = unsure.with_word(chosen)
                self._chosen_words = (*getattr(self, "_chosen_words", ()), *chosen.lower().split())
            elif not (unsure.sure and unsure.refused(reply)) and not (unsure.refused(reply) and self._right_as_heard(text)):
                if unsure.refused(reply):
                    self._refused_names = tuple(unsure.options)
                    self._name_missing = True  # perhaps a newer list has it
                _ledger(boundary_ledger.NOT_UNDERSTOOD, text, "speech", reason_code="unsure_of_a_name")
                self._speak("Okay, I didn't do anything. Please say the whole sentence again, or type that word yourself.")
                return None
            # else: an ordinary word the first ear was sure of, or right as it was heard; keep it.
            unsure = unsure.then(text)
        return text

    def _changes_a_patient(self, text: str) -> bool:
        """"Push token 5 to 3 pm", "bed 14 has left": a wrong number is another patient."""
        got = self._router.classify(text)
        name = str(got.extracted_entities.get("skill") or "") if got.handler == "skill" else ""
        from AgentCore.agent_loop import _READ_ONLY_SKILLS
        return name.startswith(("opd_", "board_")) and name not in _READ_ONLY_SKILLS

    def _settle_numbers(self, text: str, quick) -> Optional[str]:
        """A dose is believed only if two ears heard the same numbers, all of them
        (WakeService/digits.py). None: nothing is done."""
        from WakeService import digits
        from WakeService.second_ear import Doubt
        if digits.agree(text.split(), quick):
            return text
        try:
            if not self._takes_free_text(text) and not self._changes_a_patient(text):
                return text  # a plain order: its answer says the number
        except Exception:
            return text
        other = digits.other_way(text.split(), quick)
        for sentence in [text] + ([other] if other and other != text else []):
            self._set_state(JarvisState.SPEAK)
            self._speak(f"Let me check the numbers. Did you say: {sentence}? Say yes or no.")
            self._set_state(JarvisState.LISTEN)
            reply = self._stt.listen_once(timeout=8.0, answer=True) or ""
            if _is_affirmative(reply):
                return sentence
            if not Doubt.refused(reply):
                break
        _ledger(boundary_ledger.NOT_UNDERSTOOD, text, "speech", reason_code="unsure_of_a_number")
        self._speak("Okay, I didn't do anything. Please say the whole sentence again, or type the numbers yourself.")
        return None

    def _settle_high_or_low(self, text: str) -> Optional[str]:
        """"Hypotension" and "hypertension" sound nearly the same to every ear, so the
        person says which, for each place (WakeService/high_low.py). None: nothing is done."""
        from WakeService import high_low
        from WakeService.second_ear import Doubt
        chosen = list(getattr(self, "_chosen_words", ()))
        found = high_low.find(text)
        try:
            if not found or not self._takes_free_text(text) and not self._changes_a_patient(text):
                return text  # nothing is written down
        except Exception:
            return text
        for n in range(len(found)):
            if found[n].word in chosen:  # just picked by the person in the question about names
                chosen.remove(found[n].word)
                continue
            for other in (False, True):
                self._set_state(JarvisState.SPEAK)
                self._speak(high_low.question(found, n, other))
                self._set_state(JarvisState.LISTEN)
                reply = self._stt.listen_once(timeout=8.0, answer=True) or ""
                self._last_activity = time.time()
                if _is_affirmative(reply):
                    text = high_low.with_word(text, found[n], (found[n].other if other else found[n]).word)
                    found = high_low.find(text)
                    break
                if other or not Doubt.refused(reply):
                    _ledger(boundary_ledger.NOT_UNDERSTOOD, text, "speech", reason_code="unsure_high_or_low")
                    self._speak("Okay, I didn't do anything. Please say the whole sentence again, or type that word yourself.")
                    return None
        return text

    def _ask_to_play(self, routed, text: str) -> str:
        """No app was named, so the words would go to a website on a guess."""
        intent, site = routed.extracted_entities["play"], routed.extracted_entities["site"]

        def play():
            from AgentCore.skills.base import SkillResult
            if not getattr(self, "_odav", None):
                return SkillResult("I can't do actions right now: the action engine didn't load. Nothing was done.", ok=False)
            result = self._odav.run_intent(intent)
            return SkillResult(result.message, ok=result.success, recorded=True)
        self._pending_skill = ("play", text, play)
        return f"Search {site} for '{intent.message}'? That sends those words to {site}. Say yes or no."

    def _ask_to_close(self, text: str) -> str:
        """ "Close it": the name first, because "it" may be something else."""
        name = self._last_app.name
        routed = self._router.classify(text)
        intent = routed.extracted_entities.get("resolved_intent")
        if routed.handler != "action" or intent is None or not getattr(self, "_odav", None):
            return f"I can't close {name.title()} yet. Please close it yourself."

        def close():
            from AgentCore.skills.base import SkillResult
            result = self._odav.run_intent(intent)
            if result.success:
                self._last_app = None
            return SkillResult(result.message, ok=result.success, recorded=True)
        self._pending_skill = ("close_app", text, close)
        return f"Close {name.title()}? Say yes or no."

    def _remember_app(self, intent, worked: bool) -> None:
        """For "it" in the next sentence. Only an app JARVIS really worked in."""
        from AgentCore import agent_loop, followup
        name = (getattr(intent, "target", "") or "").lower()
        if worked and name in agent_loop._aliases():
            self._last_app = None if intent.action == "close_app" else followup.used(name)

    def _handle_level6_apply_confirmation(self, text: str) -> str:
        """Phase D: handle the user's reply to "want me to apply it?"
        for a verified Level6 plan. Always clears
        self._pending_level6_apply and returns a distinct, honest
        message -- applied+file list, declined, or apply_failed+reverted.
        Never applies without a clear yes -- same standard as
        _handle_install_confirmation (Phase 2c): an ambiguous reply is
        treated the same as a decline."""
        pending = self._pending_level6_apply
        self._pending_level6_apply = None

        if not _is_affirmative(text):
            return "Okay, I won't apply that change."

        global LEVEL6_ENGINE
        result = LEVEL6_ENGINE.apply(pending)

        if result.get("status") == "applied":
            files = ", ".join(result.get("files", []))
            from AgentCore.own_files import new_part
            new = any(new_part(f) for f in result.get("files", []))
            return f"Applied: {files}." + (" It is not in use yet: a person has to add it to my list first." if new else "")

        if result.get("say"):  # a locked file, or switched off meanwhile
            return result["say"]

        reverted_note = " and reverted" if result.get("reverted") else ""
        return f"Apply failed{reverted_note}: {result.get('reason')}"

    def _handle_resume(self, text: str) -> str:
        """Phase 2g: handle an affirmative "continue" after a CAPTCHA/
        login-wall block. Re-executes the ORIGINAL command -- the
        browser session persisted (platform_adapters/browser_automation.py's
        shared session), so this re-checks the block and, if the
        physician actually cleared it, proceeds with the real action.
        Always clears self._pending_resume first: if the retry hits a
        NEW block (e.g. a second CAPTCHA, or the same one because it
        wasn't actually solved), a fresh PendingResume is set by the
        normal "action" handler path this delegates to -- never leaves
        stale pending state around."""
        pending = self._pending_resume
        self._pending_resume = None
        from onboarding import clear_pending_state, persist_pending_state
        clear_pending_state()

        if pending is None:
            # Defensive: the real conversation loop only calls this when
            # self._pending_resume is not None (see the dispatch check
            # above), so this shouldn't be reachable there -- but a
            # direct/future-refactor call with no pending state should
            # get an honest answer, not an AttributeError crash.
            return "Nothing is waiting to be resumed."

        if not (hasattr(self, '_odav') and self._odav):
            return f"Still blocked: {pending.reason}"

        result = self._odav.execute(pending.original_text)
        if getattr(result, "blocked", False):
            self._pending_resume = PendingResume(original_text=pending.original_text, reason=result.message)
            persist_pending_state("resume", result.message)
            return result.message
        if result.success:
            return f"Continuing... {result.message}"
        return f"Continued, but it still failed: {result.message}"

    def _return_to_sleep(self):
        """Return to sleep mode."""
        self._set_state(JarvisState.SLEEP)
        
        # Restart wake detection
        if self._wake_detector:
            self._wake_detector.reset()
            self._wake_detector.start()
        
        print("[Service] Listening for 'Jarvis'...")
    
    def _speak(self, text: str):
        self._last_said = text
        return self._speak_in_turn(text)

    def _speak_in_turn(self, text: str):
        """Speak using TTS. Serialised: the reminder scheduler speaks from
        its own thread and must not talk over a reply (or vice versa)."""
        lock = getattr(self, "_speak_lock", None)
        if lock is None:
            return self._speak_unlocked(text)
        with lock:
            return self._speak_unlocked(text)

    def _hush(self) -> None:
        if self._tts:
            self._tts.stop()

    def _speak_unlocked(self, text: str):
        halt.spoken_now(text)
        try:
            with halt.job():
                self._say(text)
        finally:
            halt.spoken_now("")

    def _say(self, text: str):
        try:
            # Use Sprint 6 TTS if available
            if self._tts:
                self._tts.speak(text)
            else:
                raise RuntimeError("main voice not loaded")  # use the fallback below
        except Exception as e:
            print(f"[Service] TTS error: {e}")
            # Fallback
            try:
                import pyttsx3
                engine = pyttsx3.init()
                engine.say(text)
                engine.runAndWait()
            except:
                print(f"[JARVIS] {text}")

    _SENTENCE_BOUNDARY_RE = re.compile(r'[.!?]\s+')

    # Adversarial finding while testing this (2026-07-30): the naive
    # version of this split "Dr. Smith will see the patient at 3pm."
    # into "Dr." + "Smith will see the patient at 3pm." -- a genuinely
    # bad failure mode for a physician-facing voice product, since "Dr."
    # is about as common a token as this system will ever speak. Not a
    # general sentence-boundary solver (that's NLTK/spaCy territory) --
    # a bounded, honest guard against the abbreviations most likely to
    # appear in this system's actual conversational output.
    # Deliberately conservative -- "no" or "fig" were considered and
    # dropped: both are common standalone words/sentence-starters (e.g.
    # "No, that's not right.") in ordinary conversation, and including
    # them would trade a rare abbreviation-splitting glitch for a more
    # common false suppression of a real sentence boundary. Kept to
    # titles/honorifics and academic-style abbreviations, which are
    # unambiguous almost everywhere they appear.
    _ABBREVIATIONS = {
        "dr", "mr", "mrs", "ms", "prof", "sr", "jr", "st",
        "vs", "etc", "e.g", "i.e", "approx",
    }

    def _stream_and_speak_chat(self, messages, system) -> str:
        """
        S0-E9: streams LLMEngine.chat_stream() and speaks each completed
        sentence as it arrives, instead of the old chat()-then-speak
        path that waited for the entire response before saying a word
        (live-measured: ~23.7s of silence for a 3-sentence answer,
        vs. a first chunk at ~2.3s). Returns the full accumulated text
        so the caller can still store it in conversation history.

        Sentence-level, not token-level: speaking mid-word or mid-clause
        as raw tokens arrive would sound worse than the flat TTS voice
        already does, not better -- the win is starting sooner, not
        chopping speech into fragments.
        """
        buffer = ""
        full_text = ""
        held = []

        def speak_checked(sentence: str) -> None:
            # Clinical-fact guard, second layer (owner decision 22 Dec):
            # a sentence stating a clinical quantity is never spoken.
            if held or halt.asked():
                return
            from AgentCore import clinical_fact_guard
            if clinical_fact_guard.check_answer(sentence):
                held.append(sentence)
                self._speak(clinical_fact_guard.REFUSAL.format(reference=clinical_fact_guard.reference()))
                return
            self._speak(sentence)

        for chunk in halt.pieces(self._llm.chat_stream(messages, system)):
            buffer += chunk
            full_text += chunk
            buffer = self._speak_complete_sentences(buffer, speak_fn=speak_checked)
            if held:
                break  # stop generating; nothing more of this answer is spoken

        # Speak whatever's left -- the final sentence often has no
        # trailing punctuation captured before the stream ends.
        if buffer.strip() and not held:
            speak_checked(buffer.strip())

        if held:
            _ledger(boundary_ledger.CLINICAL_FACT_REFUSED, getattr(self, "_last_user_text", ""), "llm",
                    reason_code="answer_check:chat")
            from AgentCore import clinical_fact_guard
            return clinical_fact_guard.REFUSAL.format(reference=clinical_fact_guard.reference())
        return full_text.strip()

    def _speak_complete_sentences(self, buffer: str, speak_fn=None) -> str:
        """
        Speaks every complete sentence in buffer, skipping boundaries
        that are really just an abbreviation ("Dr.", "e.g.") rather than
        a real sentence end. Returns whatever's left unspoken (the
        trailing incomplete sentence, or the abbreviation-adjacent text
        that needs more input before it can be judged).
        """
        last_spoken_end = 0
        for match in self._SENTENCE_BOUNDARY_RE.finditer(buffer):
            candidate = buffer[last_spoken_end:match.start() + 1].strip()
            last_word = candidate.rstrip(".!?").split()[-1].lower() if candidate else ""
            if last_word in self._ABBREVIATIONS:
                continue  # not a real boundary -- keep accumulating
            if candidate:
                (speak_fn or self._speak)(candidate)
            last_spoken_end = match.end()

        return buffer[last_spoken_end:]

    # ============================================================
    # SPRINT 6: CONVERSATIONAL INTELLIGENCE
    # ============================================================
    
    def _initialize_conversation(self) -> bool:
        """Initialize Sprint 6+7 conversation components. Returns False
        if the router/LLM layer could not be built (Phase 5b: there is no
        old brain left to quietly fall back to, so say so instead)."""
        try:
            from AgentCore.llm_engine import LLMEngine
            from AgentCore.tts_engine import TTSEngine
            from AgentCore.intent_router import IntentRouter
            from AgentCore.cpu_guard import CPUGuard
            from AgentCore.conversation_manager import ConversationManager
            from AgentCore.prompt_templates import PromptTemplates
            
            self._llm = LLMEngine()
            # S0-E9: warm the model in the background rather than blocking
            # startup on it -- a cold-load measured ~7.6s live, and startup
            # is already ~16s against a <3s target (D3). By the time wake
            # word + STT actually produce a first utterance, the model
            # should already be resident in memory.
            if self._llm.is_available():
                threading.Thread(target=self._llm.warm_up, daemon=True).start()
            self._tts = TTSEngine()
            self._tts.get_ready()
            self._router = IntentRouter()
            self._cpu_guard = CPUGuard()
            self._conversation = ConversationManager()
            
            # Set JARVIS system prompt
            self._conversation.set_system(PromptTemplates.JARVIS_SYSTEM)
            
            # Start CPU monitoring
            self._cpu_guard.start()
            
            # Sprint 7: RAG and ODAV
            try:
                from AgentCore.rag_engine import RAGEngine
                from AgentCore.odav_loop import ODAVLoop
                
                self._rag = RAGEngine()
                self._odav = ODAVLoop()
                print("[Service] RAG + ODAV initialized")
            except ImportError as e:
                print(f"[Service] RAG/ODAV not available: {e}")
                self._rag = None
                self._odav = None
            
            print("[Service] Conversation components initialized")
            print(f"[Service] LLM Available: {self._llm.is_available()}")
            ok = True
            
            # Sprint 8: Learning System (guarded)
            if _LEARNING_AVAILABLE and _learning_gate and _learning_gate.enabled('learning_system'):
                try:
                    self._learning = LearningSystem()
                    print("[Service] Learning System initialized (shadow mode)")
                except Exception as le:
                    print(f"[Service] Learning System init skipped: {le}")
                    self._learning = None
            
        except Exception as e:
            print(f"[Service] Conversation init error: {e}")
            return False
        return ok
    
    def _conversation_loop(self, single_command: bool = False):
        """
        Multi-turn conversation loop.
        
        LISTEN → THINK → SPEAK → LISTEN (repeat)
        Exit on: silence timeout, goodbye, or max turns

        single_command (--service mode, Phase 5b): one command, then back
        to sleep; waits COMMAND_TIMEOUT for it instead of SILENCE_TIMEOUT.
        Same handling as conversation mode -- it used to write the command
        to input.txt, which nothing read in that mode (D28).
        """
        global MODE_ENGINE, LEVEL6_ENGINE
        turn_count = 0
        max_turns = 1 if single_command else 20
        silence_timeout = self.COMMAND_TIMEOUT if single_command else self.SILENCE_TIMEOUT
        from AgentCore import session_words
        goodbye_phrases = session_words.GOODBYE
        # Review M2: these end the session only as the whole reply ("cancel"),
        # never inside a command ("cancel my reminders").
        whole_reply_only = list(session_words.NEVER_MIND) if single_command else []
        
        print("[Convo] Entering conversation loop...")
        self._last_activity = time.time()
        
        said_again, self._refused_names, heard_any = False, (), False
        self._did_something = False  # talk in the room after a false wake-up is not work
        while self._running and (turn_count < max_turns or (single_command and self._question_pending())):
            # Check silence timeout
            if time.time() - self._last_activity > silence_timeout:
                print("[Convo] Silence timeout")
                self._speak("Going to sleep.")
                break
            if halt.asked():
                halt.forget()
                # Stopped while JARVIS was asking, or while an order waits for a sign-in: a later "yes" must not do it.
                asking, waiting = self._question_pending(), getattr(self, "_pending_resume", None) is not None
                self._drop_questions(waiting_too=True)
                if asking or waiting:
                    self._speak("Okay, I won't do it." if asking else "Okay. I've also dropped the order that was waiting for your sign-in.")
                self._last_activity = time.time()
            if heard_any and not self._question_pending():
                self._tell_ear_trouble()
            
            # LISTEN
            self._set_state(JarvisState.LISTEN)
            # "continue" after a sign-in page runs an order again, so it is an answer too.
            if self._question_pending():
                from AgentCore.phone_link.door import MAY_ANSWER_SKILLS
                asked = getattr(self, "_pending_skill", None)
                text = self._hear_answer(here=asked is not None and asked[0] in MAY_ANSWER_SKILLS)
            else:
                text = self._stt.listen_once(timeout=8.0, answer=getattr(self, "_pending_resume", None) is not None)
            
            if not text:
                continue
            
            text, heard_any = text.strip(), True
            print(f"[Convo] User: '{text}'")

            self._last_activity = time.time()
            turn_count += 1
            
            # Check goodbye (whole words, so "byelaw" or "maybe" never match)
            # Whole reply only, ignoring filler: "ok bye jarvis" ends the
            # session; "send goodbye to mom on whatsapp" is a command.
            said = re.sub(r"[^\w\s']", " ", text.lower())
            said = said.replace("thank you", " ")
            filler = {"jarvis", "ok", "okay", "thanks", "alright", "now", "for", "please"}
            said = " ".join(w for w in said.split() if w not in filler)
            if said in goodbye_phrases or said in whole_reply_only:
                self._speak("Going to sleep." if single_command else "Goodbye.")
                break

            # --service mode kept its "shut down" voice command: stops
            # JARVIS itself (never the PC), only after a spoken yes.
            if single_command and text.lower().strip(" .!") in session_words.SHUT_DOWN:
                self._speak("Are you sure you want to shut down JARVIS? Say yes to confirm.")
                confirm = self._stt.listen_once(timeout=5.0, answer=True)
                if confirm and _is_affirmative(confirm):
                    self._speak("Shutting down. Goodbye.")
                    self._running = False
                else:
                    self._speak("Shutdown cancelled.")
                break

            # On-demand full setup re-run (discoverable per onboarding's
            # own closing message: "run this walkthrough again anytime").
            if any(phrase in text.lower() for phrase in RUN_SETUP_PHRASES):
                self._set_state(JarvisState.EXECUTION)
                from onboarding import run_onboarding
                run_onboarding(speak_fn=self._speak)
                self._set_state(JarvisState.LISTEN)
                self._last_activity = time.time()
                continue

            # On-demand availability re-scan -- forces an immediate
            # refresh outside the periodic cycle, reusing the exact same
            # AvailabilityChecker.refresh() the periodic thread and
            # onboarding's own scan use (see onboarding.rescan_now).
            if any(phrase in text.lower() for phrase in RESCAN_PHRASES):
                self._set_state(JarvisState.EXECUTION)
                from onboarding import rescan_now
                response = rescan_now()
                self._set_state(JarvisState.SPEAK)
                print(f"[Convo] JARVIS: '{response}'")
                self._speak(response)
                self._last_activity = time.time()
                continue

            # Phase 2c: pending install confirmation takes priority over
            # normal classification -- this turn is answering "want me to
            # install it?", not a new command.
            if self._pending_install is not None:
                self._set_state(JarvisState.EXECUTION)
                response = self._handle_install_confirmation(text)
                self._set_state(JarvisState.SPEAK)
                print(f"[Convo] JARVIS: '{response[:100]}...'")
                self._speak(response)
                self._last_activity = time.time()
                continue

            # Phase D: pending Level6 apply confirmation -- same priority
            # and "never act without a clear yes" standard as pending
            # install. This turn is answering "want me to apply it?",
            # not a new command.
            if self._pending_level6_apply is not None:
                self._set_state(JarvisState.EXECUTION)
                response = self._handle_level6_apply_confirmation(text)
                self._set_state(JarvisState.SPEAK)
                print(f"[Convo] JARVIS: '{response[:100]}...'")
                self._speak(response)
                self._last_activity = time.time()
                continue

            # A skill asked "do this? yes or no". Only a clear yes runs it.
            if getattr(self, "_pending_skill", None) is not None:
                name, asked, run = self._pending_skill
                self._pending_skill = None
                self._set_state(JarvisState.EXECUTION)
                if _is_affirmative(text):
                    result = after_yes(name, asked, run)
                    response = result.spoken()
                    if result.confirm is not None:  # "That is 'Rpt'. Shall I press it when ...?"
                        self._pending_skill = (name, asked, result.confirm)
                    if result.recorded:
                        pass
                    elif not result.ok:
                        _skill_failed(asked, name, result)
                    elif result.verified is None:
                        _ledger(boundary_ledger.UNVERIFIED, asked, "skill", action=name, reason_code="no_visible_change")
                else:
                    response = "Okay, I didn't do it."
                self._set_state(JarvisState.SPEAK)
                self._speak(response)
                self._last_activity = time.time()
                continue

            # Phase 2g: pending resume (CAPTCHA/login-wall) -- unlike
            # pending install, only an explicit affirmative consumes this;
            # anything else falls through to normal handling below so
            # other commands/questions still work while a browser sits
            # blocked (see PendingResume's docstring for why).
            if self._pending_resume is not None and _is_affirmative(text):
                self._set_state(JarvisState.EXECUTION)
                response = self._handle_resume(text)
                self._set_state(JarvisState.SPEAK)
                print(f"[Convo] JARVIS: '{response[:100]}...'")
                self._speak(response)
                self._last_activity = time.time()
                continue

            # A medicine or a place may hide in the everyday words the first
            # listening wrote. JARVIS asks; it never puts the name in by itself.
            from WakeService.second_ear import Doubt
            take = getattr(self._stt, "take_doubt", None)
            unsure = take() if callable(take) else None
            self._chosen_words = ()  # what was picked counts for that sentence only
            take = getattr(self._stt, "take_numbers", None)
            quick = take() if callable(take) else None  # now: the questions below are heard by the same ears
            if not isinstance(unsure, Doubt):
                self._refused_names = ()  # a refusal counts for the next sentence only
            if isinstance(unsure, Doubt) or isinstance(quick, list):
                if isinstance(unsure, Doubt):
                    text = self._settle_names(text, unsure)
                if text is not None and isinstance(quick, list):
                    text = self._settle_numbers(text, quick)
                self._last_activity = time.time()
            if text is not None:
                text = self._settle_high_or_low(text)
            if text is None:
                if single_command and not said_again:
                    said_again = True  # "please say it again" must be possible
                    turn_count -= 1
                continue

            # "Morning round": a job the person taught. Its orders go the usual way from here.
            text = self._job_called(text)
            if text is None:
                continue
            try:  # "Open the browser": the person's own word for Chrome
                from AgentCore.about_you import in_your_words
                text = in_your_words(text)
            except Exception as e:
                print(f"[About you] {type(e).__name__}")

            # "Save it", "close it": the app JARVIS worked in a moment ago.
            from AgentCore import followup
            as_said = text
            about_it = followup.order(text, getattr(self, "_last_app", None))
            if about_it:
                print(f"[Convo] '{text}' is about {self._last_app.name}")
                text = about_it
                if about_it.startswith("close "):
                    response = self._ask_to_close(text)
                    self._set_state(JarvisState.SPEAK)
                    self._speak(response)
                    self._last_activity = time.time()
                    continue

            # Agent loop: a request with several steps is planned over registered
            # tools only (owner decision, channel row 15). What then runs, and with
            # how many questions, is the person's choice (AgentCore/permissions.py).
            from AgentCore import agent_loop
            if agent_loop.is_multi_step(text):
                self._set_state(JarvisState.THINK)
                chosen = agent_loop.mode()
                if chosen in ("supervised", "auto"):
                    agent_plan = agent_loop.plan(text, self._router)
                    # "Clean the wound and then close it" may be all note, so it is asked about before typing.
                    doubt = chosen == "auto" and followup.in_doubt(as_said, agent_loop.split_steps(text), bool(about_it))
                    response = self._run_plan(agent_plan, auto=chosen == "auto" and not doubt)
                else:
                    response, agent_plan = agent_loop.respond(text, self._router)
                self._did_something = self._did_something or agent_plan.ok
                if not agent_plan.ok:
                    _ledger(boundary_ledger.NOT_UNDERSTOOD, text, "agent_plan", reason_code="plan:invalid")
                self._set_state(JarvisState.SPEAK)
                print(f"[Convo] JARVIS: '{response[:100]}...'")
                self._speak(response)
                self._last_activity = time.time()
                continue

            # Route intent
            intent = self._router.classify(text)
            print(f"[Convo] Intent: {intent.intent_type.value} → {intent.handler}")
            self._did_something = self._did_something or intent.handler in ("action", "skill", "rhinal_capture")
            
            # Learning System: enhanced classification (shadow mode)
            if self._learning and self._learning.gate.enabled('intent_graph'):
                try:
                    ls_intent = self._learning.intent.classify_intent(text)
                    print(f"[Learning] Intent type: {ls_intent.intent_type} (conf={ls_intent.confidence:.2f})")
                except Exception:
                    pass  # non-critical, shadow only
            
            # THINK
            self._set_state(JarvisState.THINK)
            
            response = None
            response = None
            spoken_already = False

            # --- ADDITION: Level-6 Engine Hook ---
            try:
                # Only an order the router knows as one about code, never a word in it: "fix" and
                # "debug" anywhere used to count, so "open prefix" would have started it.
                if intent.handler == "code_engine" and code_writing.is_on():
                    from AgentCore.level6.orchestrator import Level6Coordinator
                    if 'LEVEL6_ENGINE' not in globals():
                        global LEVEL6_ENGINE
                        # Previously constructed with no llm= argument at
                        # all, so Planner always fell back to
                        # _mock_plan() (an empty plan) regardless of
                        # anything else about Level6 -- it was
                        # unreachable in practice even when enabled.
                        from AgentCore.code_engine.tier2.llm_adapter import LLMAdapter
                        LEVEL6_ENGINE = Level6Coordinator(llm=LLMAdapter())
                    print(f"[Level-6] Handling request: {text}")
                    res = LEVEL6_ENGINE.handle_request(text, context={"user":"owner", "cwd":os.getcwd()})
                    if res.get("plan"):
                        print(json.dumps(res["plan"], indent=2))

                    if res.get("status") == "verified":
                        # Phase D: never apply automatically -- hold
                        # a pending confirmation and ask, same
                        # standard as the install-confirmation gate
                        # (Phase 2c). The next turn answers this,
                        # not a new command (see the
                        # _pending_level6_apply routing check above).
                        from AgentCore.level6.orchestrator import PendingLevel6Apply
                        self._pending_level6_apply = PendingLevel6Apply(
                            request_id=res["request_id"],
                            plan=res["plan"],
                            sandbox_dir=res["sandbox_result"].get("sandbox_dir", ""),
                            target_dir=res.get("target_dir", os.getcwd()),
                            explain=res.get("explain"),
                            risk_score=res.get("risk_score", 0.0),
                        )
                        files = ", ".join(
                            step.get("target", "") for step in res["plan"] if step.get("target")
                        )
                        self._speak(
                            f"I have a verified fix ready: {res.get('explain') or 'no summary given'}. "
                            f"Files: {files or 'none'}. Want me to apply it?"
                        )
                    else:
                        if res.get("say"):
                            _ledger(boundary_ledger.REFUSED, text, "level6",
                                    reason_code="locked_file" if res["status"] == "locked" else "code_writing_off")
                            self._speak(res["say"])
                        else:
                            self._speak(f"Level-6 Plan: {res.get('status')}. Risk: {res.get('risk_score')}")
                    continue
            except Exception as e:
                print(f"[Level-6] Error: {e}")
                _ledger(boundary_ledger.FAILED, text, "level6", reason_code=f"exception:{type(e).__name__.lower()}")
            # --- END LEVEL-6 ADDITION ---

            # Code Engine Hook
            if halt.asked():  # understood, but not begun
                self._set_state(JarvisState.SPEAK)
                self._speak(halt.NOT_BEGUN)
                continue

            if intent.handler == "skill" and self._router.skills is not None:
                # v3.24: reminders, volume, brightness, mic/speaker check,
                # weather, camera, image generation (AgentCore/skills).
                self._set_state(JarvisState.EXECUTION)
                if intent.extracted_entities.get("skill") in ("weather", "camera_describe"):  # they only look, and can take long
                    try:
                        result = halt.unless_told(self._router.skills.run, text)
                    except halt.Stopped:
                        continue
                else:
                    result = self._router.skills.run(text)
                print(f"[Skill] {intent.extracted_entities.get('skill')}: ok={result.ok}")
                response = result.spoken()
                if getattr(result, "confirm", None) is not None:
                    self._pending_skill = (intent.extracted_entities.get("skill", ""), text, result.confirm)
                if not result.ok:
                    _skill_failed(text, intent.extracted_entities.get("skill", ""), result)

            elif intent.handler == "ask_to_play":
                response = self._ask_to_play(intent, text)

            elif intent.handler == "code_engine" and CODE_ENGINE:
                self._set_state(JarvisState.EXECUTION)
                print(f"[CodeEngine] Handling: {text}")
                result = CODE_ENGINE.handle_command(text, context={"user": "owner", "cwd": os.getcwd()})
                if _code_result_is_success(result):
                    if result.get("dry_run", True):
                        response = f"I have prepared a dry run: {result.get('patch_summary')}"
                    else:
                        response = f"I have written the file at {result.get('file_path')}"
                else:
                    response = f"Code task failed: no output produced for '{text}'"
                    _ledger(boundary_ledger.FAILED, text, "code_engine", reason_code="code_task_no_output")

            elif intent.handler == "code_engine" and not code_writing.is_on():
                response = code_writing.OFF_MESSAGE
                _ledger(boundary_ledger.REFUSED, text, "code_engine", reason_code="code_writing_off")

            elif intent.handler == "code_engine":  # it is on, and failed above (that is in the log already)
                response = "I couldn't finish that work on the code. Nothing was changed."

            elif intent.handler == "rhinal_capture":
                # RHINAL MCP integration: capture a thought into the
                # physician's Rhinal vault. Same "special handler checked
                # directly in this elif chain" shape as code_engine above
                # -- not routed through CommandRouter/ResolutionGate/
                # AdapterBase, since Rhinal isn't a GUI platform with an
                # install-detection question; it's always available if
                # configured, unavailable (with an honest reason) if not.
                #
                # DEC-002/D15: this branch bypasses the Intent path, so it
                # also bypasses UIExecutor.execute_intent(), the audit
                # chokepoint -- an external vault write with no record.
                # Closed in handle_rhinal_capture() via AgentCore.mcp_audit,
                # which reuses the audit *mechanism* without routing this
                # through the GUI-shaped machinery described above.
                self._set_state(JarvisState.EXECUTION)
                response = handle_rhinal_capture(
                    text, intent.extracted_entities.get("capture_text", "")
                )

            elif intent.handler in RHINAL_OTHER_HANDLERS:
                # RHINAL 13-tool wiring phase: same non-Intent-path shape as
                # rhinal_capture above, for the same reason (not a GUI
                # platform, no install-detection question). Read-only tools
                # have no audit chokepoint gap to close (mcp_audit.py's own
                # scope is external writes); the 5 write-capable tools are
                # individually wrapped in audited_mcp_write() inside
                # handle_rhinal_other() itself.
                self._set_state(JarvisState.EXECUTION)
                response = handle_rhinal_other(intent.handler, text, intent.extracted_entities)

            elif intent.handler == "action":
                # Execute action with ODAV loop if available
                self._set_state(JarvisState.EXECUTION)
                if hasattr(self, '_odav') and self._odav:
                    result = self._odav.execute(text)
                    self._remember_app(intent.extracted_entities.get("resolved_intent"), result.success)
                    if getattr(result, "blocked", False):
                        # Phase 2g: CAPTCHA/login-wall -- pause, tell the
                        # physician plainly, wait for "continue". Not a
                        # failure, not a silent retry, not an infinite hang.
                        if self._pending_resume is not None:
                            # A second block arrived while an earlier one
                            # was still unresolved. There is only one
                            # pending-resume slot, so the earlier one is
                            # about to be replaced -- say so plainly
                            # instead of silently dropping it (found via
                            # adversarial testing: without this, saying
                            # "continue" later would silently retry the
                            # WRONG command with no indication the first
                            # block was ever abandoned).
                            response = (
                                f"Note: I still had '{self._pending_resume.original_text}' waiting on "
                                f"a manual step -- switching to this new one instead. {result.message}"
                            )
                        else:
                            response = f"{result.message}"
                        self._pending_resume = PendingResume(original_text=text, reason=result.message)
                        from onboarding import persist_pending_state
                        persist_pending_state("resume", result.message)
                    else:
                        response = _told(result)
                else:
                    # Used to write input.txt for the old brain and say
                    # "Done." without anything running (D30).
                    response = ("I can't do actions right now: the action engine didn't load. "
                                "Nothing was done.")
                    _ledger(boundary_ledger.FAILED, text, "action", reason_code="action_engine_missing")

            elif (intent.handler in ("action_no_adapter", "action_platform_unknown")
                  and self._try_start_menu(text)):
                # No connector, but the Start menu has it (opening may run alone).
                response = self._start_menu_reply

            elif intent.handler == "action_no_adapter":
                # Phase 2c gate: platform recognized, no real adapter --
                # do not offer to install (a fabricated/nonexistent
                # adapter means installing wouldn't make it controllable).
                gate_result = intent.extracted_entities.get("gate_result")
                response = gate_result.message if gate_result else "I don't know how to control that yet."
                _ledger(boundary_ledger.NO_ADAPTER, text, "action",
                        platform=getattr(gate_result, "adapter_key", "") or "", reason_code="gate:no_adapter")

            elif intent.handler == "action_not_installed":
                # Phase 2c gate: real adapter exists, app isn't installed.
                # Offer to install; wait for explicit confirmation next turn.
                gate_result = intent.extracted_entities.get("gate_result")
                if gate_result and gate_result.winget_id is None:
                    response = gate_result.message  # nothing to install, so nothing to ask
                elif gate_result:
                    from AgentCore.resolution_gate import PendingInstall
                    self._pending_install = PendingInstall(
                        original_text=text,
                        platform_display_name=gate_result.platform_display_name,
                        adapter_key=gate_result.adapter_key,
                        winget_id=gate_result.winget_id,
                    )
                    from onboarding import persist_pending_state
                    persist_pending_state("install", f"install {gate_result.platform_display_name}")
                    response = gate_result.message
                else:
                    response = "That app isn't installed."
                unsure = getattr(gate_result, "unsure", False) is True
                _ledger(boundary_ledger.FAILED if unsure else boundary_ledger.NOT_INSTALLED, text, "action",
                        platform=getattr(gate_result, "adapter_key", "") or "",
                        reason_code="gate:app_list_unreadable" if unsure else "gate:not_installed")

            elif intent.handler == "action_platform_unknown":
                # PLATFORM_UNKNOWN honest-failure fix (item 2): this text
                # named something to open/close/launch/start/run that
                # ResolutionGate doesn't recognize as any known platform.
                # Previously fell through to ODAVLoop's raw OBSERVE/
                # DECIDE/ACT pipeline, whose open_app fallback shells out
                # via subprocess.Popen with no honest check first --
                # Windows' own cryptic error then surfaced almost
                # verbatim (reported live via "open warfare", v3.14).
                # Reported honestly here instead, matching action_no_
                # adapter/action_not_installed's style -- never offers to
                # install, since an unrecognized name isn't a real,
                # fabricated, or even named adapter to install.
                target = intent.extracted_entities.get("attempted_target") or "that"
                response = f"I don't recognize '{target}' as an app or platform I can open."
                _ledger(boundary_ledger.UNKNOWN_TARGET, text, "action", reason_code="gate:unknown_target")

            elif intent.handler == "llm" and clinical_fact_guard.check(text).refuse:
                # Owner decision (22 Dec): JARVIS does not give clinical facts.
                # Refused before any model sees the question (D42: the small
                # model said normal BP is "70-130 mm Hg"). Measured miss rate:
                # docs/clinical_fact_guard.md -- not complete coverage.
                guard = clinical_fact_guard.check(text)
                response = guard.message
                _ledger(boundary_ledger.CLINICAL_FACT_REFUSED, text, "llm", reason_code=f"question_type:{guard.category}")

            elif intent.handler == "llm" and not open_chat.is_on():
                # Owner decision (22 Dec): open-ended chat is off by default.
                response = open_chat.OFF_MESSAGE
                _ledger(boundary_ledger.REFUSED, text, "llm", reason_code="open_chat_off")

            elif intent.handler == "llm" and self._llm and self._llm.is_available():
                # Check CPU before LLM
                if self._cpu_guard and not self._cpu_guard.should_proceed("llm"):
                    response = "System is busy. Please try again."
                    _ledger(boundary_ledger.FAILED, text, "llm", reason_code="cpu_busy")
                else:
                    # Use RAG if available for grounded answers
                    self._last_user_text = text
                    if hasattr(self, '_rag') and self._rag:
                        gone = threading.Event()
                        try:
                            rag_response = halt.unless_told(
                                self._rag.query, text, notify=lambda t: gone.is_set() or halt.asked() or self._speak(t))
                        except halt.Stopped:
                            gone.set()
                            continue
                        response = rag_response.text
                        if response in stays_here.SENTENCES:
                            _ledger(boundary_ledger.REFUSED, text, "llm", reason_code="patient_stays_here")
                        if any(clinical_fact_guard.check_answer(s)
                               for s in re.split(r"(?<=[.!?])\s+", response or "")):
                            response = clinical_fact_guard.REFUSAL.format(reference=clinical_fact_guard.reference())
                            _ledger(boundary_ledger.CLINICAL_FACT_REFUSED, text, "llm", reason_code="answer_check:lookup")
                    else:
                        # Standard LLM response -- streamed (S0-E9).
                        # chat() waited for the full response before
                        # speaking anything; live-measured, that's ~23.7s
                        # of silence vs. a first chunk at ~2.3s. Speaks
                        # each completed sentence as it arrives instead
                        # of waiting for the whole thing, then skips the
                        # generic end-of-loop self._speak(response) below
                        # via spoken_already so the answer isn't spoken
                        # twice.
                        self._conversation.add_user(text)
                        system, messages = self._conversation.get_context()

                        self._set_state(JarvisState.SPEAK)
                        response = self._stream_and_speak_chat(messages, system)
                        spoken_already = True

                    self._conversation.add_assistant(response)
                    
            elif intent.handler == "canned":
                # Simple response
                if intent.intent_type.value == "confirm":
                    response = "Okay."
                elif intent.intent_type.value == "abort":
                    response = "Cancelled."
                    break
            
            if not response:
                response = "I'm not sure how to help with that."
                if intent.handler == "llm":
                    # Review L-2: the chat model being unavailable is a failure,
                    # not "not understood".
                    _ledger(boundary_ledger.FAILED, text, "llm", reason_code="llm_unavailable")
                else:
                    _ledger(boundary_ledger.NOT_UNDERSTOOD, text, intent.handler or "",
                            reason_code=f"no_reply:{(intent.handler or 'none').lower()}")

            if halt.asked() and not spoken_already:
                response = self._after_stop(response, intent)

            # SPEAK
            self._set_state(JarvisState.SPEAK)
            print(f"[Convo] JARVIS: '{response[:100]}...'")
            if not spoken_already:
                self._speak(response)
            self._last_activity = time.time()
        
        # Review M1 (and re-check): a yes/no question JARVIS asked must not
        # be answered by the first words of the NEXT wake-up, in either mode.
        # If it is still open here (silence), drop it.
        if self._question_pending():
            print("[Convo] Dropping an unanswered question before going to sleep")
            # The on-disk marker (onboarding.persist_pending_state) is kept, so
            # the next start still says something was left unanswered.
            self._drop_questions()

        if heard_any:
            self._tell_ear_trouble()
        self._offer_new_words()

        # Return to sleep
        print(f"[Convo] Exiting after {turn_count} turns")
        self._return_to_sleep()

    def _try_start_menu(self, text: str) -> bool:
        """Open an app that has no connector. False: not an open request, or
        no such app, so the caller gives its usual honest answer."""
        from platform_adapters import any_app
        try:
            out = any_app.open_from_words(text)
        except halt.Stopped:
            out = any_app.Outcome(False, False, halt.STOPPED, "stopped")
        if out is None or out.code in ("no_app", "no_start_menu") and "apps match" not in out.text:
            return False
        from AgentCore.skills.base import audit_skill
        warning = audit_skill("any_app", "open", "app:start_menu", "open an app from the Start menu", ok=out.ok,
                              error="" if out.ok else out.code)
        self._start_menu_reply = f"{out.text} ({warning})" if warning else out.text
        self._start_menu_out = out
        if not out.ok:
            _ledger(boundary_ledger.FAILED, text, "action", action="open_app", reason_code="start_menu:" + out.code)
        elif out.verified is None:
            _ledger(boundary_ledger.UNVERIFIED, text, "action", action="open_app", reason_code="start_menu:no_window")
        if out.ok and out.text.endswith(" is open."):
            from AgentCore import followup
            self._last_app = followup.used(out.text.removesuffix(" is open."))
        return True

    def _drop_questions(self, waiting_too: bool = False) -> None:
        """`waiting_too`: also the order that waits until somebody signed in on a page."""
        self._pending_install = None
        self._pending_level6_apply = None
        self._pending_skill = None
        if waiting_too and getattr(self, "_pending_resume", None) is not None:
            self._pending_resume = None
            from onboarding import clear_pending_state
            clear_pending_state()

    def _after_stop(self, response: str, intent) -> str:
        """The person said stop while this was worked out. Nobody wants the long answer then,
        but what is done already must be said."""
        if self._question_pending():
            self._drop_questions()
            return "Okay, I won't do it."
        if any(s in response for s in halt.SENTENCES) or "told to stop" in response:
            return response
        from AgentCore.agent_loop import _READ_ONLY_SKILLS
        if intent.handler == "llm" or intent.extracted_entities.get("skill") in _READ_ONLY_SKILLS:
            return "Okay."
        if re.match(r"(?:sorry\b|I (?:couldn't|can't|could not)|that didn't work|code task failed|failed\b|no\b)", response, re.I):
            return response  # it didn't go through
        return f"That had already started, so it went through. {response}"

    def _question_pending(self) -> bool:
        """A yes/no question JARVIS asked and is waiting on (install it?,
        apply it?). PendingResume is not one: it waits for an explicit
        "continue" and lets other commands through meanwhile."""
        return (getattr(self, "_pending_install", None) is not None
                or getattr(self, "_pending_level6_apply", None) is not None
                or getattr(self, "_pending_skill", None) is not None)
    
    def stop(self):
        """Stop the service."""
        print("[Service] Stopping...")
        self._running = False
        self._set_state(JarvisState.SHUTDOWN)
        halt.close()

        if self._wake_detector:
            self._wake_detector.stop()

        if self._cpu_guard:
            self._cpu_guard.stop()

        if self._availability_rescanner:
            self._availability_rescanner.stop()

        if self._reminder_scheduler:
            self._reminder_scheduler.stop()
        if self._remote:
            self._remote.stop()
        if getattr(self, "_phone", None):
            self._phone.stop()

        print("[Service] Stopped")


# ============================================================
# NORMAL INTERACTIVE MODE (Original behavior)
# ============================================================

def _run(conversation_mode: bool) -> None:
    """Start the one brain JARVIS has (Phase 5b). If it cannot start, say
    why and exit non-zero -- there is no older mode to fall back to."""
    service = PersistentWakeService(conversation_mode=conversation_mode, force_setup=("--setup" in sys.argv))
    if not service.start():
        print("JARVIS could not start: speech or the assistant brain failed to load (see the lines above).")
        sys.exit(1)


# ============================================================
# ENTRY POINT
# ============================================================

if __name__ == "__main__":
    # Parse command line
    if "--health" in sys.argv:
        # Health check — show learning system status
        print("JARVIS Health Check")
        print("=" * 40)
        if _LEARNING_AVAILABLE:
            ls = LearningSystem()
            import json
            print(json.dumps(ls.health(), indent=2))
            pending = 0
            if ls.human:
                pending = ls.human.pending_count()
            print(f"Pending approvals: {pending}")
        else:
            print("Learning system: NOT INSTALLED")
        sys.exit(0)
    elif "--validate-platforms" in sys.argv:
        print("--- [Invariant 1] Startup Validation ---")
        try:
            from AgentCore.ui_agent.ui_agent_main import UIAgentMain
            agent = UIAgentMain()
            
            from AgentCore.ui_agent.adapter_registry import registry
            platforms = set()
            for alist in registry.adapters.values():
                for a in alist:
                    if hasattr(a, 'platform'): platforms.add(a.platform.lower())
            
            search_path = "AgentCore/platform_adapters"
            folders = [f.name for f in os.scandir(search_path) if f.is_dir() and f.name != "__pycache__"]
            
            print(f"✅ No uncaught exceptions")
            print(f"✅ Folder count: {len(folders)}")
            print(f"✅ Registration count: {len(platforms)}")
            
            if len(platforms) >= len(folders):
                print("✅ Count of discovered folders <= count of registered platforms")
            else:
                print(f"🚨 FAILED: {len(folders)} folders but only {len(platforms)} platforms")
                
        except Exception as e:
            print(f"🚨 FAILED: Startup Validation Exception: {e}")
            sys.exit(1)
            
    elif "--dry-run" in sys.argv:
        # Step 3: Planner Hard Invariant
        instruction = sys.argv[sys.argv.index("--dry-run") + 1] if len(sys.argv) > sys.argv.index("--dry-run") + 1 else "unknown"
        from AgentCore.ui_agent.ui_agent_main import UIAgentMain
        import json
        agent = UIAgentMain()
        
        # We need a way to get the plan without execution
        intent = agent._infer_action(instruction)
        if "unknown" in instruction:
             intent["platform"] = "unknown_app"
             
        adapter, plan = agent.planner.plan(intent, {})
        
        output = {
            "plan_length": len(plan),
            "fallback_level": "unknown" if "UnknownAppFallback" in adapter.__class__.__name__ else "ui",
            "adapter": adapter.__class__.__name__
        }
        print(json.dumps(output, indent=2))
        sys.exit(0)

    elif "--background" in sys.argv or "--daemon" in sys.argv:
        # The same conversation loop, just quieter. --daemon is an old name for it.
        if "--daemon" in sys.argv:
            print("[Deprecated] --daemon is now called --background.")
        print("Starting JARVIS in BACKGROUND mode...")
        import logging
        logging.basicConfig(level=logging.WARNING)  # Suppress most output
        _run(conversation_mode=True)
    elif "--service" in sys.argv or os.environ.get("JARVIS_SERVICE_MODE"):
        # One command per wake word, same brain as conversation mode.
        print("Starting JARVIS in SERVICE mode (one command per wake word)...")
        _run(conversation_mode=False)
    else:
        # --convo, or no flag at all. The old default ("normal mode") sent
        # your voice to a website through a browser (D27); it is gone.
        print("Starting JARVIS in CONVERSATION mode...")
        _run(conversation_mode=True)