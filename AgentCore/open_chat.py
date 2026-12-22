"""Is open-ended AI chat allowed? (Owner decision, 22 Dec 2026: off by default.)

Off covers every answer the general model would give, including looked-up
(RAG) answers. Anything unreadable or unexpected in the flag file means OFF.
"""
from __future__ import annotations

from pathlib import Path

FLAG_FILE = Path(__file__).resolve().parent.parent / "feature_flags" / "open_chat.yaml"

OFF_MESSAGE = ("General chat is turned off, so I can't answer open questions. "
               "I can still open apps, type, set reminders, and check records.")


def is_on() -> bool:
    try:
        import yaml
        return (yaml.safe_load(FLAG_FILE.read_text(encoding="utf-8")) or {}).get("enabled") is True
    except Exception:
        return False
