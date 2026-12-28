"""Which files JARVIS's code-writing part may write (blueprint, the immutable tier).

Inside JARVIS's own folder it is a short list of places, not a list of forbidden files: new
abilities and connectors, and its practice folder. Everything else (the gates, the yes, the
records, the keys, the start file, the tests, this file) is written by people, through git.
A yes does not change that: nobody is asked for one.

What this can't do: it guards files. An ability that has been approved and runs inside JARVIS
could still change JARVIS while it runs; only the stronger test box can stop that.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
_OPEN = (("platform_adapters",), ("agentcore", "skills"), ("projects",))
# These lie in the open places and hold gates, the yes, or the check behind "done".
_LOCKED = {
    "platform_adapters": {"__init__", "adapter_base", "any_app", "show_me", "browser_automation", "registry", "verify",
                          "winget_installer", "gui_backend", "availability", "picture_reader", "by_picture"},
    "agentcore/skills": {"__init__", "base", "permissions", "spoken"},
}
# No "~" (Windows' short names), no ":" (hidden second content), no dot or blank at the end.
_NAME = re.compile(r"[A-Za-z0-9_](?:[A-Za-z0-9_ .-]*[A-Za-z0-9_-])?")
_KINDS = {".py", ".md", ".txt", ".json", ".yaml", ".yml"}


class Locked(PermissionError):
    """The code-writing part may not write this file."""


def inside(folder, target: str) -> Path:
    """The full path of a target within folder, or Locked. The name comes from an AI model."""
    parts = re.split(r"[\\/]", str(target))
    if not all(_NAME.fullmatch(p) for p in parts):
        raise Locked(f"{target}: not a plain file name")
    base = Path(folder).resolve()
    path = base.joinpath(*parts).resolve()  # follows links
    if path == base or not path.is_relative_to(base):
        raise Locked(f"{target}: outside the folder")
    return path


def _data() -> Path:
    return (Path.home() / ".jarvis").resolve()


def check(folder, target: str) -> Path:
    """The full path if the code-writing part may write target in folder, or Locked."""
    path = inside(folder, target)
    if path.is_relative_to(_data()):
        raise Locked(f"{target}: JARVIS's own settings and records")
    try:
        parts = [p.lower() for p in path.relative_to(ROOT).parts]
    except ValueError:
        if str(path).lower().startswith(str(ROOT).lower() + os.sep):  # written in other letters
            raise Locked(f"{target}: JARVIS's own files")
        return path  # another project of the person's
    place = next((o for o in _OPEN if tuple(parts[:len(o)]) == o and len(parts) > len(o)), None)
    if place is None:
        raise Locked(f"{target}: JARVIS's own files")
    rest = parts[len(place):]
    if place == ("projects",):
        return path
    # The first part's bare name: "any_app/__init__.py" would be loaded in place of "any_app.py".
    if rest[0].split(".")[0] in _LOCKED["/".join(place)] or "__pycache__" in rest or rest[-1] == "conftest.py":
        raise Locked(f"{target}: JARVIS's own files")
    if Path(rest[-1]).suffix not in _KINDS:
        raise Locked(f"{target}: not a kind of file I write")
    return path


def refused(folder, steps: Iterable[dict]) -> str:
    """The first target of a plan that may not be written, or ""."""
    for step in steps or []:
        target = step.get("target")
        if target:
            try:
                check(folder, target)
            except Locked:
                return str(target)
    return ""
