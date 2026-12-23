"""Every change as an event (blueprint, Stage 0.5: "event emission from day one").

The events ARE the record: what a list looks like now is worked out by reading
them from the start. So, unlike the audit trail, a change whose event can't be
written does not happen. Nothing is ever edited or removed; an undo is an event.

Each line holds who, when, what, why (the command's name, never the words said),
source and consent, and is signed together with the line before it. If a line
was changed, removed or added by anything but JARVIS, reading stops with
`Damaged` instead of showing a list that may be wrong. One thing is forgiven: a
last line cut short by a power failure, which was never confirmed to anyone.
"""
from __future__ import annotations

import contextlib
import getpass
import hashlib
import hmac
import json
import os
import threading
import time
from pathlib import Path
from typing import Any, Dict, Iterator, List, Tuple

_FIRST = "0" * 64
_guard = threading.RLock()


class Damaged(Exception):
    """The file was changed outside JARVIS."""


@contextlib.contextmanager
def _alone(path: Path) -> Iterator[None]:
    """One writer at a time, also across two running copies of JARVIS."""
    with _guard, open(path.with_suffix(".lock"), "a+b") as f:
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1)  # waits up to 10 s, then raises
            try:
                yield
            finally:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX)
            yield


class EventLog:
    def __init__(self, path: Path):
        from AgentCore.secure_key import resolve_key
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._key = resolve_key("events", "JARVIS_EVENTS_KEY")

    def _sign(self, event: Dict[str, Any]) -> str:
        return hmac.new(self._key, json.dumps(event, sort_keys=True, separators=(",", ":")).encode(), hashlib.sha256).hexdigest()

    def _read(self) -> Tuple[List[Dict[str, Any]], int]:
        """The events, and how many bytes of the file they fill."""
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            return [], 0
        good = raw[:raw.rfind(b"\n") + 1]
        out, before = [], _FIRST
        for n, line in enumerate(good.splitlines()):
            try:
                event = json.loads(line)
                signed = event.pop("hmac")
                right = event["prev"] == before and event["seq"] == n and hmac.compare_digest(signed, self._sign(event))
            except (ValueError, KeyError, TypeError, AttributeError):
                right = False
            if not right:
                raise Damaged(f"line {n + 1} of {self.path.name}")
            before = signed
            out.append({**event, "hmac": signed})
        return out, len(good)

    def events(self) -> List[Dict[str, Any]]:
        with _guard:
            return self._read()[0]

    def change(self, decide) -> Any:
        """`decide(events)` returns (event or None, answer). It runs while nobody
        else can write, so it judges the list as it really is. Raises OSError if
        the event can't be saved: then nothing has changed."""
        with _alone(self.path):
            events, size = self._read()
            event, answer = decide(events)
            if event is None:
                return answer
            event = {"seq": len(events), "ts": round(time.time(), 3), "who": getpass.getuser(), "source": "voice",
                     "consent": "direct_user_action", **event, "prev": events[-1]["hmac"] if events else _FIRST}
            line = json.dumps({**event, "hmac": self._sign(event)}, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
            with open(self.path, "r+b" if self.path.exists() else "xb") as f:
                f.truncate(size)  # drops only a last line that was cut short
                f.seek(size)
                try:
                    f.write(line)
                    f.flush()
                    os.fsync(f.fileno())
                except OSError:
                    with contextlib.suppress(OSError):  # half-saved is not saved
                        f.truncate(size)
                    raise
            return answer
