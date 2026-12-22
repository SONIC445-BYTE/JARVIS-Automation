"""One resolved command: which connector, which action, on what."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict


@dataclass
class Intent:
    adapter: str
    action: str
    target: str = ""
    message: str = ""
    destructive: bool = False
    meta: Dict[str, str] = field(default_factory=dict)
    # Phase 2a bugfix (5th instance of the router-hands-adapters-an-
    # unclean-value bug family): True when this action needs a genuine
    # dictated message (requires_message) AND requires an independently
    # real target (requires_target) -- e.g. send_message -- but no
    # explicit message-marker content (" saying ", " that says ", etc.)
    # was actually found. Distinct from message == "" meaning "no
    # message was ever intended": this means "a message was clearly
    # intended (the action requires one) but nothing extractable was
    # said." Callers (see UIExecutor.execute_intent) must surface this
    # as an honest "I didn't catch what you wanted to say", never
    # silently no-op and never fall back to router-internal leftover
    # text (see CommandRouter.resolve()'s docstring for why that
    # leftover text is never real content for this action shape).
    message_required_but_missing: bool = False
    # DEC-002: the original, unparsed text that produced this Intent --
    # didn't exist on this dataclass before (nothing needed it), but the
    # audit trail's "why" field needs the physician's actual words, not
    # just the parsed adapter/action/target. Populated by
    # CommandRouter.resolve(); defaults to "" for any other Intent
    # construction site so this is purely additive, not a behavior
    # change for existing callers.
    source_text: str = ""
