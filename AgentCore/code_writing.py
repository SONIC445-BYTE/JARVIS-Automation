"""The switch for JARVIS's code-writing part (AgentCore/level6). Owner decision (24 Dec): off.

It was off before too, but by accident: feature_flags/level6_engine.yaml said "enabled: true" while
jarvis.py looked for a line "mode:" that the file never had. Now everybody reads "enabled".
"""
from __future__ import annotations

from pathlib import Path

FLAG_FILE = Path(__file__).resolve().parent.parent / "feature_flags" / "level6_engine.yaml"

OFF_MESSAGE = ("I don't work on code or make files like that yet. That part of me is switched off "
               "until its safety locks are finished, so nothing was done.")


def is_on(flag_file=None) -> bool:
    """Only YAML's true counts (true, yes, on). A missing or broken file means off."""
    try:
        import yaml
        return (yaml.safe_load(Path(flag_file or FLAG_FILE).read_text(encoding="utf-8")) or {}).get("enabled") is True
    except Exception:
        return False
