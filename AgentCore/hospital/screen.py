"""A list on the screen: a page in a folder of this PC, no server and no internet.
JARVIS writes the list to `list.js` after each change; the page reads it again
every half second. The step number is in the window's title, so JARVIS can see
whether the screen really shows the latest change.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional


def write(page: Path, page_name: str, data: Dict[str, Any], where: Path) -> None:
    where.mkdir(parents=True, exist_ok=True)
    # A script file, because a page opened from a folder may not read data files.
    # "<" is written as a code so that no note can end the script or add to it.
    text = "show(" + json.dumps(data, ensure_ascii=True).replace("<", "\\u003c") + ");\n"
    new = where / f"list.js.{os.getpid()}-{threading.get_ident()}"  # two copies of JARVIS must not share it
    new.write_text(text, encoding="ascii")
    try:
        for tries in range(5):
            try:
                os.replace(new, where / "list.js")
                break
            except PermissionError:  # Windows, while the page is reading it
                if tries == 4:
                    raise
                time.sleep(.1)
    finally:
        new.unlink(missing_ok=True)
    if not (where / page_name).exists() or (where / page_name).read_bytes() != page.read_bytes():
        shutil.copyfile(page, where / page_name)


def is_open(title: str) -> bool:
    from platform_adapters.verify import window_titles
    return any(title in t for t in window_titles() or ())


def shows(title: str, step: int, timeout: float = 3.0) -> Optional[bool]:
    """Does the window show this step within `timeout`? None: can't read the screen."""
    from platform_adapters.verify import wait_for_title
    seen = wait_for_title(rf"^{title}{step}\b", timeout=timeout, poll=0.2)
    return None if seen is None else bool(seen)


def open_window(page: Path) -> bool:
    """Its own window in Edge (part of Windows); else the usual browser."""
    page = page.resolve()
    for base in ("ProgramFiles(x86)", "ProgramFiles", "LocalAppData"):
        edge = Path(os.environ.get(base) or "-") / "Microsoft" / "Edge" / "Application" / "msedge.exe"
        if edge.is_file():
            subprocess.Popen([str(edge), "--no-first-run", f"--app={page.as_uri()}"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
    if not hasattr(os, "startfile"):
        return False
    os.startfile(str(page))
    return True
