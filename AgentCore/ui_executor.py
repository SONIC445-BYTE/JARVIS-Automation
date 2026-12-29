"""
The one place a registered connector is run, audited and reported.

It has no clicking, typing or launching of its own. The old blind handlers
(type into whatever is in front, shell out, taskkill) were removed on
22 Dec 2026 (review H1).
"""

import time
from typing import Dict, Any, Optional
from dataclasses import dataclass
from enum import Enum

from AgentCore import halt
from AgentCore.stays_here import StaysHere


class ExecutionStatus(Enum):
    """Action execution status."""
    SUCCESS = "success"
    FAILED = "failed"
    TIMEOUT = "timeout"
    ELEMENT_NOT_FOUND = "element_not_found"
    PERMISSION_DENIED = "permission_denied"
    # Phase 2g: a CAPTCHA/login-wall was detected -- distinct from
    # FAILED. A block isn't a failure, it's a pause: the caller should
    # surface the reason and wait for a human to clear it, then retry
    # the same command, not report an error and give up.
    BLOCKED = "blocked"
    STOPPED = "stopped"  # the person said stop in the middle (AgentCore/halt.py)


@dataclass
class ExecutionResult:
    """Result of action execution."""
    status: ExecutionStatus
    step_id: int
    action_type: str
    target: Optional[str] = None
    error: Optional[str] = None
    duration_ms: float = 0
    metadata: Dict = None
    
    def __post_init__(self):
        if self.metadata is None:
            self.metadata = {}
    
    @property
    def ok(self) -> bool:
        return self.status == ExecutionStatus.SUCCESS
    
    def to_dict(self) -> Dict:
        return {
            "status": self.status.value,
            "step_id": self.step_id,
            "action_type": self.action_type,
            "target": self.target,
            "error": self.error,
            "duration_ms": self.duration_ms,
            "ok": self.ok
        }


class UIExecutor:
    """Runs one resolved Intent through its connector."""

    def __init__(self, adapter_dry_run: bool = False):
        self._adapters = None
        self._adapter_dry_run = adapter_dry_run

    # ============ Adapter-routed execution (Phase 2a) ============

    def execute_intent(self, intent) -> ExecutionResult:
        """
        Execute a resolved Intent (see AgentCore/command_router.py) by
        dispatching to the matching adapter's declared method. There is no
        fallback: with no registered adapter, nothing is done.

        DEC-002: this is the single pre-adapter chokepoint every
        Intent passes through regardless of which adapter/action it
        resolves to, so it's also the single place the who/what/when/
        why/source/consent audit record is emitted, covering every
        return path below without each adapter needing its own
        emission call.

        Two distinct failure modes, sequenced deliberately:
        - Configuration-class (the audit trail's key can't be resolved
          at all) is checked FIRST, before the action runs -- a genuine
          hard stop that actually blocks the action, matching D2's
          fail-closed discipline. Checking this only *after* running
          the action (an earlier draft of this method did exactly that)
          would mean the action already happened by the time the
          "stop" fires -- not a hard stop at all, just an exception
          thrown after the fact with the real result lost. Caught here
          specifically.
        - Transient (a write failure once the log is already
          resolvable, e.g. disk full mid-session) never blocks the
          action -- it's checked *after*, folded into
          result.metadata['audit_write_warning'] so the physician-
          facing caller (ODAVLoop) can speak it, never silently lost in
          a log file.
        """
        start_time = time.time()
        try:
            from AgentCore.audit_trail import get_clinical_audit_log
            get_clinical_audit_log()
        except Exception as e:
            from AgentCore.secure_key import KeyConfigurationError
            if isinstance(e, KeyConfigurationError):
                refused = ExecutionResult(
                    status=ExecutionStatus.FAILED,
                    step_id=0,
                    action_type=getattr(intent, "action", ""),
                    target=getattr(intent, "target", ""),
                    error=(
                        f"Can't proceed -- the audit trail isn't configured ({e}). "
                        f"This needs to be fixed before real actions can run."
                    ),
                    duration_ms=(time.time() - start_time) * 1000,
                )
                from AgentCore import boundary_ledger
                boundary_ledger.record(
                    boundary_ledger.REFUSED, utterance=getattr(intent, "source_text", "") or "",
                    intent="action", platform=getattr(intent, "adapter", ""), action=getattr(intent, "action", ""),
                    reason_code="audit_not_configured",
                )
                return refused
            # Unexpected (not a KeyConfigurationError) -- don't silently
            # swallow, but don't treat as the same hard stop either;
            # log loudly and let the action proceed, matching the
            # transient-failure treatment rather than blocking on
            # something that isn't actually the known configuration
            # failure mode.
            print(f"*** [UIExecutor] Unexpected error checking the audit log before acting: {e} ***")

        result = self._execute_intent_inner(intent)
        self._emit_audit_for_intent(intent, result)
        # Boundary Ledger (S05-E3): every job not provably done, at the same
        # chokepoint as the audit trail. Never blocks or changes the result.
        from AgentCore import boundary_ledger
        boundary_ledger.record_execution_result(intent, result)
        return result

    def _emit_audit_for_intent(self, intent, result: "ExecutionResult") -> None:
        """
        Called after the action has already run -- only transient
        write failures reach here (the configuration-class check
        already happened before the action, in execute_intent()), so
        this never blocks or changes result; it only ever adds a
        visible warning to result.metadata if the write itself failed.
        """
        try:
            from AgentCore.audit_trail import emit_clinical_action
            audit_result = emit_clinical_action(
                what_adapter=getattr(intent, "adapter", ""),
                what_action=getattr(intent, "action", ""),
                what_target=getattr(intent, "target", ""),
                why=getattr(intent, "source_text", ""),
                outcome_status=("drafted_not_sent" if (result.metadata or {}).get("drafted")
                                else "unverified" if result.ok and (result.metadata or {}).get("verified") is None
                                else result.status.value),
                outcome_ok=result.ok,
                outcome_error=result.error,
            )
        except Exception as e:
            print(f"*** [UIExecutor] Audit emission raised unexpectedly: {e} -- action result is unaffected. ***")
            result.metadata["audit_write_warning"] = (
                f"Audit record could not be written ({e}). The action itself completed; "
                f"this needs attention."
            )
            return

        if not audit_result.ok:
            result.metadata["audit_write_warning"] = (
                f"Audit record could not be written ({audit_result.error}) -- queued for "
                f"retry, not lost. The action itself completed; this needs attention."
                if audit_result.queued_to_fallback else
                f"Audit record could not be written or queued ({audit_result.error}). "
                f"The action itself completed; this needs urgent attention."
            )

    def _execute_intent_inner(self, intent) -> ExecutionResult:
        start_time = time.time()

        # 5th instance of the router-hands-adapters-an-unclean-value bug
        # family: CommandRouter.resolve() sets this when an action needs
        # a genuine dictated message but none was extractable (see
        # AgentCore/intent.py's message_required_but_missing
        # docstring). Checked here, before any adapter is touched, so
        # this is a single central gate rather than a per-adapter patch,
        # and so no adapter ever gets called with the empty/missing
        # message this flag exists to prevent silently masking.
        meta = getattr(intent, "meta", None)
        unclear = meta.get("unclear") if isinstance(meta, dict) else None
        if unclear or getattr(intent, "message_required_but_missing", False):
            who = f" to {intent.target}" if intent.target else ""
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                step_id=0,
                action_type=intent.action,
                target=intent.target,
                error=unclear or f"I didn't catch what you wanted to say{who} -- please include it, e.g. '...saying <message>'.",
                duration_ms=(time.time() - start_time) * 1000,
            )

        adapter = self._get_adapter(intent.adapter)

        if intent.action == "read_unread":
            # The text a connector read was dropped here and JARVIS said "I
            # did that". Nothing is read until reading aloud is built, and
            # other people's messages will need a yes first (owner decision).
            name = intent.adapter.replace("_desktop", "").replace("_browser", "").replace("_", " ")
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                step_id=0,
                action_type=intent.action,
                target=intent.target,
                error=f"I can't read things out from {name} yet, so I didn't read anything. I can open it for you.",
                duration_ms=(time.time() - start_time) * 1000,
            )

        if adapter is not None and adapter.supports(intent.action):
            reaches_people = (getattr(adapter, "REACHES_PEOPLE", False) is True
                              and intent.action == "send_message")
            if halt.asked():
                return ExecutionResult(
                    status=ExecutionStatus.STOPPED,
                    step_id=0,
                    action_type=intent.action,
                    target=intent.target,
                    error=halt.NOT_BEGUN,
                    duration_ms=(time.time() - start_time) * 1000,
                )
            try:
                if hasattr(adapter, "last_report"):
                    adapter.last_report = ""
                    adapter.last_verified = None
                drafted = False
                if reaches_people:
                    from platform_adapters.adapter_base import send_or_draft
                    value, drafted = send_or_draft(adapter, intent.target, intent.message)
                else:
                    value = self._invoke_adapter_action(adapter, intent)
                ok = bool(value)
                report = getattr(adapter, "last_report", "") or ""
                unsure = reaches_people and not ok and getattr(adapter, "last_verified", None) is not False
                if unsure:
                    # It didn't say "prepared" and didn't say "not done".
                    report = ("I can't tell whether that message went out. "
                              "Please check the app before trying again.")
                # Review F5: True = seen on screen, False = check failed,
                # None = done but not checked. No report means not checked.
                verified = getattr(adapter, "last_verified", None) if report and not unsure else None
                return ExecutionResult(
                    status=ExecutionStatus.SUCCESS if ok else ExecutionStatus.FAILED,
                    step_id=0,
                    action_type=intent.action,
                    target=intent.target,
                    error=None if ok else (report or None),
                    duration_ms=(time.time() - start_time) * 1000,
                    metadata={"adapter": intent.adapter, "value": value, "report": report,
                              "verified": verified, "drafted": drafted},
                )
            except halt.Stopped:
                return ExecutionResult(
                    status=ExecutionStatus.STOPPED,
                    step_id=0,
                    action_type=intent.action,
                    target=intent.target,
                    error=halt.STOPPED_MESSAGE if reaches_people else halt.STOPPED,
                    duration_ms=(time.time() - start_time) * 1000,
                )
            except StaysHere as e:  # words about a patient on their way to a website
                return ExecutionResult(
                    status=ExecutionStatus.PERMISSION_DENIED,
                    step_id=0,
                    action_type=intent.action,
                    target=intent.target,
                    error=str(e),
                    duration_ms=(time.time() - start_time) * 1000,
                )
            except Exception as e:
                # Phase 2g: a CAPTCHA/login-wall is a pause, not a
                # failure -- checked by type, not string-matched, so a
                # browser adapter's BlockedError is never confused with
                # a genuine error. platform_adapters.browser_automation
                # is imported lazily here (not at module load) for the
                # same reason element_finder.py imports UIScanner
                # lazily: most adapters never need it, and Playwright
                # shouldn't become a load-time dependency for the ones
                # that don't.
                try:
                    from platform_adapters.browser_automation import BlockedError
                    is_blocked = isinstance(e, BlockedError)
                except ImportError:
                    is_blocked = False

                if is_blocked:
                    return ExecutionResult(
                        status=ExecutionStatus.BLOCKED,
                        step_id=0,
                        action_type=intent.action,
                        target=intent.target,
                        error=e.reason,
                        duration_ms=(time.time() - start_time) * 1000,
                    )
                return ExecutionResult(
                    status=ExecutionStatus.FAILED,
                    step_id=0,
                    action_type=intent.action,
                    target=intent.target,
                    error=("I can't tell whether that message went out. Please check the app before trying again."
                           if reaches_people else str(e)),
                    duration_ms=(time.time() - start_time) * 1000,
                )

        return ExecutionResult(
            status=ExecutionStatus.FAILED,
            step_id=0,
            action_type=intent.action,
            target=intent.target,
            error=f"No adapter registered for '{intent.adapter}' that can do '{intent.action}'. Nothing was done.",
            duration_ms=(time.time() - start_time) * 1000,
        )

    def _get_adapter(self, adapter_key: str):
        if self._adapters is None:
            self._adapters = self._build_adapter_registry()
        return self._adapters.get(adapter_key)

    def _build_adapter_registry(self) -> Dict[str, Any]:
        try:
            from platform_adapters.registry import create_default_adapters
            from AgentCore.action_log import ActionLogger

            return create_default_adapters(logger=ActionLogger(), dry_run=self._adapter_dry_run)
        except ImportError as e:
            print(f"[UIExecutor] Adapter registry unavailable: {e}")
            return {}

    @staticmethod
    def _invoke_adapter_action(adapter, intent):
        if intent.action == "open_app":
            return adapter.open_app()
        if intent.action == "close_app":
            return adapter.close_app()
        if intent.action == "send_message":
            return adapter.send_message(intent.target, intent.message)
        if intent.action == "read_unread":
            return adapter.read_unread()
        # Future platform-specific actions (e.g. Netflix play/pause, or
        # Phase 2d's calculate/new_tab/etc.): the convention is a method
        # on the adapter named exactly after ActionSpec.name, called with
        # (target, message) -- adapters that don't need either just
        # declare them as unused/defaulted parameters.
        method = getattr(adapter, intent.action, None)
        if method is None:
            raise AttributeError(f"Adapter for '{intent.adapter}' has no method '{intent.action}'")
        return method(intent.target, intent.message)
