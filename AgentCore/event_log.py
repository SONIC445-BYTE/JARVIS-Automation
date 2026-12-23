"""Every change as an event (blueprint, Stage 0.5: "event emission from day one").

The events ARE the record: what a list looks like now is worked out by reading
them from the start. So, unlike the audit trail, a change whose event can't be
written does not happen. Nothing is ever edited or removed; an undo is an event.

Each line holds who, when, what, why (the command's name, never the words said),
source and consent, and is signed together with the line before it. How many
lines there are, and the last signature, is also kept in another folder. If a
line was changed, removed or added by anything but JARVIS, or the file was
deleted or replaced by an older copy, reading stops with `Damaged` instead of
showing a list that may be wrong. One thing is forgiven: a last line cut short
by a power failure, which was never confirmed to anyone.

Limit: someone who changes BOTH places (puts back older copies, or deletes the
count and then the last lines) isn't noticed. That needs a record on another
computer (Stage 2).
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
from typing import Any, Dict, Iterator, List, Optional, Tuple

_FIRST = "0" * 64
_guard = threading.RLock()


class Damaged(Exception):
    """The file was changed outside JARVIS."""


class SaveUnknown(OSError):
    """The disk failed, and it isn't sure whether the change is in the file."""


def _heads() -> Path:
    return Path(os.environ.get("JARVIS_EVENT_HEADS_DIR") or Path.home() / ".jarvis" / "event_heads")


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
        self._head = _heads() / (hashlib.sha256(str(self.path.resolve()).lower().encode()).hexdigest()[:24] + ".json")

    def _sign(self, event: Dict[str, Any]) -> str:
        return hmac.new(self._key, json.dumps(event, sort_keys=True, separators=(",", ":")).encode(), hashlib.sha256).hexdigest()

    def _read(self) -> Tuple[List[Dict[str, Any]], int]:
        """The events, and how many bytes of the file they fill."""
        try:
            raw = self.path.read_bytes()
        except FileNotFoundError:
            raw = b""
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
        self._compare(out)
        return out, len(good)

    def _compare(self, events: List[Dict[str, Any]]) -> None:
        """Against the count kept elsewhere. The file may be ahead of it (the power
        failed between the two), never behind."""
        try:
            head = json.loads(self._head.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError):
            raise Damaged("the count kept beside the record can't be read")
        try:
            n, last = head["lines"], head["last"]
            ok = hmac.compare_digest(head["hmac"], self._sign({"lines": n, "last": last})) and len(events) >= n and events[n - 1]["hmac"] == last
        except (KeyError, TypeError, IndexError):
            ok = False
        if not ok:
            raise Damaged(f"lines are missing from {self.path.name}")

    def _keep_count(self, lines: int, last: str) -> None:
        head = {"lines": lines, "last": last}
        try:
            self._head.parent.mkdir(parents=True, exist_ok=True)
            new = self._head.with_suffix(".new")
            new.write_text(json.dumps({**head, "hmac": self._sign(head)}), encoding="utf-8")
            os.replace(new, self._head)
        except OSError as e:  # the change itself is saved; only this extra check is behind
            print(f"[Events] could not keep the count: {type(e).__name__}")

    def set_aside(self) -> Optional[Path]:
        """Keeps a damaged record under another name, so that a new one can begin."""
        with _alone(self.path):
            old = self.path.with_name(f"{self.path.stem}.damaged-{time.strftime('%Y%m%d-%H%M%S')}{self.path.suffix}")
            if self.path.exists():
                os.replace(self.path, old)
            if self._head.exists():
                os.replace(self._head, self._head.with_name(self._head.stem + time.strftime(".damaged-%Y%m%d-%H%M%S.json")))
            return old if old.exists() else None

    def events(self) -> List[Dict[str, Any]]:
        with _alone(self.path):  # also for reading: the file and the count must belong together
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
            signed = self._sign(event)
            line = json.dumps({**event, "hmac": signed}, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"
            with open(self.path, "r+b" if self.path.exists() else "xb") as f:
                f.truncate(size)  # drops only a last line that was cut short
                f.seek(size)
                try:
                    f.write(line)
                    f.flush()
                    os.fsync(f.fileno())
                except OSError as e:
                    try:
                        f.truncate(size)  # half-saved is not saved
                    except OSError:
                        raise SaveUnknown(str(e)) from e
                    raise
            self._keep_count(len(events) + 1, signed)
            return answer
