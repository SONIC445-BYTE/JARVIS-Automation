"""Which files JARVIS's code-writing part may write (blueprint, the immutable tier).

Inside JARVIS's own folder it may only ADD: a new ability or a new connector. Only in "projects",
where it practises, may it also change its own work. What is there already (the gates, the yes, the records, the keys, every ability
that asks before it acts, the tests, this file) is changed by people, through git. A yes does not
change that: nobody is asked for one.

What this can't do: it guards files. An ability that has been approved and runs inside JARVIS
could still change JARVIS while it runs; only the stronger test box can stop that.
"""
from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterable

ROOT = Path(__file__).resolve().parents[1]
_OPEN = (("platform_adapters",), ("AgentCore", "skills"))  # spelled as on disk; resolve() gives that spelling
_KINDS = {".py", ".md", ".txt", ".json", ".yaml", ".yml"}
# Nothing Windows reads differently: "~" (short names), ":" (hidden second content), a dot or
# blank at the end, or the names of devices ("nul.py" would vanish).
_NAME = re.compile(r'[^\x00-\x1f<>:"|?*~]*[^\x00-\x1f<>:"|?*~. ]')
_DEVICE = re.compile(r"(con|prn|aux|nul|(?:com|lpt)[\d¹²³]|conin\$|conout\$) *(\..*)?", re.IGNORECASE)

OWN = ("That would change my own program. All I can add to it, after your yes, is a new ability "
       "or a new connector. I changed nothing.")
PLACE = "The plan wanted to write a file in a place or with a name I'm not allowed to use. I changed nothing."


class Locked(PermissionError):
    """The code-writing part may not write this file. The text is what JARVIS says."""


def inside(folder, target: str) -> Path:
    """The full path of a target within folder, or Locked. The name comes from an AI model."""
    parts = re.split(r"[\\/]", str(target))
    parts = parts[next((i for i, p in enumerate(parts) if p != "."), len(parts)):]  # "./x.py"
    if not parts or not all(_NAME.fullmatch(p) and not _DEVICE.fullmatch(p) and p.lower() != ".git" for p in parts):
        raise Locked(PLACE)
    base = Path(folder).resolve()
    path = base.joinpath(*parts).resolve()  # follows links
    if path == base or not path.is_relative_to(base):
        raise Locked(PLACE)
    return path


def _private(path: Path) -> bool:
    """JARVIS's settings and records, also where a JARVIS_... setting has moved them."""
    for place in [Path.home() / ".jarvis", *(v for k, v in os.environ.items() if k.startswith("JARVIS_") and v)]:
        try:
            if path.is_relative_to(Path(place).resolve()):
                return True
        except (OSError, ValueError, RuntimeError):
            continue
    return False


def check(folder, target: str) -> Path:
    """The full path if the code-writing part may write target in folder, or Locked."""
    path = inside(folder, target)
    if _private(path):
        raise Locked(PLACE)
    if not str(path).lower().startswith(str(ROOT).lower() + os.sep):
        # Another project of the person's. Their whole home folder is no project: it also holds
        # what Windows starts by itself.
        if Path.home().resolve().is_relative_to(Path(folder).resolve()):
            raise Locked(PLACE)
        return path
    parts = path.parts[len(ROOT.parts):]
    low = [p.lower() for p in parts]
    if low[0] == "projects" and len(low) > 1:
        # Not the test box and the safety copies, which lie there too: a changed pytest in the
        # box would call any plan a verified one.
        if low[1].startswith((".", "_", "sandbox", "test_sandbox")):
            raise Locked(OWN)
        return path
    place = next((o for o in _OPEN if parts[:len(o)] == o and len(parts) > len(o)), None)
    if place is None or path.exists() or path.suffix.lower() not in _KINDS:
        raise Locked(OWN)
    here = ROOT.joinpath(*place)
    for name, plain in zip(parts[len(place):], low[len(place):]):
        stem = plain.split(".")[0]
        # Tests would run with ours. A new "any_app/" would be loaded in place of "any_app.py".
        if stem in ("tests", "conftest", "__pycache__") or stem.startswith("test_") or plain.rsplit(".", 1)[0].endswith("_test"):
            raise Locked(OWN)
        if not (here / name).is_dir() and here.is_dir() and stem in {p.name.lower().split(".")[0] for p in here.iterdir()}:
            raise Locked(OWN)
        here = here / name
    return path


def new_part(file: str) -> bool:
    """Something added to JARVIS itself: nothing uses it until a person adds it to a list."""
    path = Path(file)
    return path.is_relative_to(ROOT) and path.relative_to(ROOT).parts[0].lower() != "projects"


def refused(folder, steps: Iterable[dict]) -> str:
    """What JARVIS says when a plan names a file that may not be written, or ""."""
    for step in steps or []:
        if step.get("target"):
            try:
                check(folder, step["target"])
            except Locked as e:
                return str(e)
            except OSError:  # a name too long for the disk
                return PLACE
    return ""
