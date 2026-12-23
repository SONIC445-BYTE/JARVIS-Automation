"""The practice OPD list on the screen (AgentCore/hospital/screen.py)."""
from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

from AgentCore.hospital import screen

PAGE = Path(__file__).with_name("opd_page.html")
PAGE_NAME = "practice-opd.html"
TITLE = "Practice OPD, step "


def write(events: List[Dict[str, Any]], patients: List[Dict[str, Any]], where: Path) -> None:
    screen.write(PAGE, PAGE_NAME, {"step": len(events), "patients": patients}, where)


def is_open() -> bool:
    return screen.is_open(TITLE)


def shows(step: int, timeout: float = 3.0) -> Optional[bool]:
    return screen.shows(TITLE, step, timeout)


def open_window(where: Path) -> bool:
    return screen.open_window(where / PAGE_NAME)
