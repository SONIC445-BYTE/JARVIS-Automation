"""What JARVIS may do without asking. The person chooses by voice (owner's order, 23 Dec 2026).

  agent   jobs of several steps ("open Notepad and type ...")
          ask    says the plan, starts after a yes, and asks again before every step
                 that changes something (the default)
          auto   says the plan and starts. It still asks before the steps in
                 ALWAYS_ASKS; no setting turns those questions off
          off    only says the plan
  words   the list of medicines and places kept on GitHub
          ask    asks when the list on this PC is old; connects only after a yes
                 (the default)
          auto   looks once a week by itself
          off    never connects

Kept in ~/.jarvis/permissions.json on this PC (or JARVIS_PERMISSIONS_FILE). A
missing or damaged file means "ask". It is changed only by a spoken order at this
PC, said on its own: never by a phone, a step of a plan, or text on a screen.
Limit: the file isn't protected. Another program that already runs as you on this PC
could write "auto" into it, as it could press keys by itself.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Dict

CHOICES = ("ask", "auto", "off")
DEFAULTS = {"agent": "ask", "words": "ask"}
ALWAYS_ASKS = ("messages to people, reading people's messages, closing or saving anything, adding to a note that already has text, "
               "pressing buttons in other apps, the patient list, and anything I don't know well")


def file() -> Path:
    return Path(os.environ.get("JARVIS_PERMISSIONS_FILE") or Path.home() / ".jarvis" / "permissions.json")


def _read() -> Dict[str, str]:
    try:
        said = json.loads(file().read_text(encoding="utf-8"))
        return {k: v for k, v in said.items() if k in DEFAULTS and v in CHOICES}
    except (OSError, ValueError, AttributeError, TypeError):
        return {}


def get(what: str) -> str:
    return _read().get(what, DEFAULTS[what])


def choose(what: str, choice: str) -> None:
    """Raises OSError if it can't be kept."""
    if what not in DEFAULTS or choice not in CHOICES:
        raise ValueError(f"{what}={choice}")
    f = file()
    f.parent.mkdir(parents=True, exist_ok=True)
    part = f.with_suffix(".part")
    part.write_text(json.dumps({**DEFAULTS, **_read(), what: choice}, indent=2), encoding="utf-8")
    os.replace(part, f)
