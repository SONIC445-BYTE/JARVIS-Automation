"""Runs one spoken action through the registered connectors, and nothing else."""

import time
from typing import Optional
from dataclasses import dataclass
from enum import Enum


class ODAVPhase(Enum):
    """Current phase of ODAV loop."""
    OBSERVE = "observe"
    DECIDE = "decide"
    ACT = "act"
    VERIFY = "verify"


def _ledger(outcome: str, command: str, reason_code: str, action: str = "", workarounds=()) -> None:
    """Boundary Ledger entry for ODAV paths that never reach
    UIExecutor.execute_intent() (which records its own)."""
    from AgentCore import boundary_ledger
    boundary_ledger.record(outcome, utterance=command, intent="action", action=action,
                           reason_code=reason_code, workarounds=workarounds)


@dataclass
class ODAVResult:
    """Result of ODAV execution."""
    success: bool
    message: str
    phase_reached: ODAVPhase
    steps_executed: int
    execution_time_ms: int
    reflection: Optional[str] = None
    # Phase 2g: True when a browser adapter hit a CAPTCHA/login-wall.
    # Distinct from success=False -- a block is a pause awaiting a human,
    # not a failure. jarvis.py's conversation loop checks this to decide
    # whether to report failure or start the pending-resume flow.
    blocked: bool = False
    #: True: seen on the screen. None: done, but nothing could confirm it.
    verified: Optional[bool] = None


class ODAVLoop:
    """Runs ONE command: route it, and if it names a registered connector and
    action, run that through UIExecutor and report what was seen. Anything else
    is refused. (It once guessed steps of its own; see execute().)"""

    def __init__(self):
        self._executor = None
        self._router = None

    def _init_modules(self):
        """Initialize modules on first use."""
        if self._router is not None:
            return
        from .ui_executor import UIExecutor
        from .intent_router import IntentRouter
        self._executor = UIExecutor()
        self._router = IntentRouter()

    def adapter(self, key: str):
        """The connector itself, or None. For looking only: actions go through run_intent."""
        self._init_modules()
        return self._executor._get_adapter(key)

    def execute(self, command: str) -> ODAVResult:
        """
        Execute a command through ODAV loop.
        
        Args:
            command: Natural language command
            
        Returns:
            ODAVResult with execution details
        """
        start_time = time.time()

        print(f"\n{'='*50}")
        print(f"[ODAV] Command: {command}")
        print(f"{'='*50}")
        
        try:
            self._init_modules()
            # Route intent first
            if self._router:
                intent_result = self._router.classify(command)
                if intent_result.handler == "llm":
                    # This is a conversation, not an action
                    return ODAVResult(
                        success=True,
                        message="Routed to conversation handler",
                        phase_reached=ODAVPhase.DECIDE,
                        steps_executed=0,
                        execution_time_ms=int((time.time() - start_time) * 1000)
                    )

                resolved_intent = intent_result.extracted_entities.get("resolved_intent")
                if resolved_intent is not None and self._executor is not None:
                    return self.run_intent(resolved_intent, start_time)

            # Nothing registered fits. There used to be a second engine here that
            # guessed steps and ran them blind: it typed into whatever window was
            # in front and pressed Enter ("search for hello mom in whatsapp and
            # open it" could send a message), gave spoken words to a Windows
            # command, and force-closed programs. Removed 22 Dec 2026 (review H1).
            # Actions run only through registered connectors and skills.
            _ledger("not_understood", command, "no_registered_action")
            return ODAVResult(
                success=False,
                message="I'm not sure exactly what to do there, so I didn't do anything. Ask for one thing at a time "
                        "and name the app, like 'open Chrome'.",
                phase_reached=ODAVPhase.DECIDE,
                steps_executed=0,
                execution_time_ms=int((time.time() - start_time) * 1000)
            )

        except Exception as e:
            return self._crashed(command, e, start_time)

    @staticmethod
    def _crashed(command: str, e: Exception, start_time: float) -> ODAVResult:
        _ledger("failed", command, f"exception:{type(e).__name__.lower()}")
        return ODAVResult(
            success=False,
            message=f"Execution error: {str(e)}",
            phase_reached=ODAVPhase.ACT,
            steps_executed=0,
            execution_time_ms=int((time.time() - start_time) * 1000)
        )

    def run_intent(self, resolved_intent, start_time: Optional[float] = None) -> ODAVResult:
        """Run one already understood action. Its words are never read as a
        command again (review M1)."""
        start_time = start_time or time.time()
        try:
            self._init_modules()
            return self._run_intent(resolved_intent, start_time)
        except Exception as e:
            return self._crashed(resolved_intent.source_text, e, start_time)

    def _run_intent(self, resolved_intent, start_time: float) -> ODAVResult:
        print(f"\n[ODAV] Resolved adapter command: {resolved_intent.adapter}.{resolved_intent.action}")
        exec_result = self._executor.execute_intent(resolved_intent)

        from AgentCore.ui_executor import ExecutionStatus
        if exec_result.status == ExecutionStatus.BLOCKED:
            # Phase 2g: a CAPTCHA/login-wall, not a failure --
            # message is the honest, physician-facing reason;
            # blocked=True tells the caller (jarvis.py) to
            # start the pending-resume flow instead of
            # reporting an error.
            return ODAVResult(
                success=False,
                message=exec_result.error or "Blocked, waiting for you to complete a step manually.",
                phase_reached=ODAVPhase.VERIFY,
                steps_executed=0,
                execution_time_ms=int((time.time() - start_time) * 1000),
                blocked=True,
            )

        report = (exec_result.metadata or {}).get("report") or ""
        # Review F5: no bare "OK" -- an action with no check of
        # its own says so.
        message = (exec_result.error or report
                   or (f"I did that ({resolved_intent.action} on {resolved_intent.adapter}), "
                       f"but I couldn't check it on screen." if exec_result.ok
                       else f"{resolved_intent.action} on {resolved_intent.adapter} failed."))
        # DEC-002: an audit-write failure never blocks the
        # action (see UIExecutor.execute_intent()), but it
        # must not be silently lost in a log file either --
        # surfaced here so it actually reaches the
        # physician-facing response, not just a print().
        audit_warning = exec_result.metadata.get("audit_write_warning")
        if audit_warning:
            message = f"{message} ({audit_warning})"

        return ODAVResult(
            success=exec_result.ok,
            message=message,
            phase_reached=ODAVPhase.VERIFY,
            steps_executed=1 if exec_result.ok else 0,
            execution_time_ms=int((time.time() - start_time) * 1000),
            verified=(exec_result.metadata or {}).get("verified") if exec_result.ok else False,
        )
