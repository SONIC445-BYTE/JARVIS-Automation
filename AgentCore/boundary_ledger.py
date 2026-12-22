"""
Boundary Ledger: a flight recorder of every time a job did not get done.

Blueprint §Stage 0.5 (S05-E3) and §4.4b, scope fixed in v3.7: **capture
broad, classify downstream.** Every observed completion failure is
written here at the moment it happens, with no judgement about whose
fault it was. Nobody is ever asked "was this JARVIS's fault?" -- that
classification is made later, at analysis time, where adapter-generation
candidates are separated from human/physical blockers. Both kinds stay
here permanently.

The ledger is a RECORD, not a permission system (Planner, channel row 12).
It decides nothing at run time. It is evidence a person can use to widen
or narrow what JARVIS may do on its own.

What is stored, and what is not (channel row 19, default while the
raw-text question is open):
  * never the words that were said. Only a keyed hash of them, so the same
    failing request can be counted, and their length. The key is random,
    made on this PC, and kept OUTSIDE the ledger folder (default
    ~/.jarvis/ledger_hash_key; JARVIS_LEDGER_KEY_PATH overrides). Whoever
    is given the ledger files must never be given the key: with both, they
    could test guessed phrases against the hashes.
  * never free text from JARVIS or the screen. The reason is a fixed CODE
    ("status:failed", "gate:not_installed", "cpu_busy"...). Adapter reports
    can quote what is on screen (a Notepad document, a video title), which
    can be patient details (review L-1), so they are not stored here.
  * what was being attempted (intent kind, platform, action), the outcome
    kind, whether the result was checked on screen, workaround attempts.
  * nothing leaves the PC: plain local files, append-only, one per month.

Writing to the ledger can never break or block the action it describes:
every public call here catches its own errors and returns False.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional

SCHEMA_VERSION = 1

#: Outcome kinds. Capture-time facts only, never fault.
FAILED = "failed"                     # tried, did not happen
UNVERIFIED = "unverified"             # ran, but could not be checked on screen
BLOCKED = "blocked"                   # stopped at a CAPTCHA / sign-in / human checkpoint
REFUSED = "refused"                   # a safety gate or JARVIS's own rule refused it
NOT_INSTALLED = "not_installed"       # known app, not on this PC
NO_ADAPTER = "no_adapter"             # known app, JARVIS cannot control it yet
UNKNOWN_TARGET = "unknown_target"     # JARVIS did not recognise what to act on
NOT_UNDERSTOOD = "not_understood"     # no handler for the request at all
CLINICAL_FACT_REFUSED = "clinical_fact_refused"  # clinical-fact guard (owner decision 22 Dec)

OUTCOMES = frozenset({
    FAILED, UNVERIFIED, BLOCKED, REFUSED, NOT_INSTALLED, NO_ADAPTER,
    UNKNOWN_TARGET, NOT_UNDERSTOOD, CLINICAL_FACT_REFUSED,
})

_DEFAULT_DIR = Path(__file__).resolve().parent.parent / "data" / "boundary_ledger"
_DEFAULT_KEY = Path.home() / ".jarvis" / "ledger_hash_key"
_REASON_CODE = re.compile(r"^[a-z0-9_]+(:[a-z0-9_.\-]+)*$")
_SESSION_ID = uuid.uuid4().hex[:12]
_lock = threading.Lock()


def ledger_dir() -> Path:
    override = os.environ.get("JARVIS_LEDGER_DIR")
    return Path(override) if override else _DEFAULT_DIR


def key_path() -> Path:
    override = os.environ.get("JARVIS_LEDGER_KEY_PATH")
    return Path(override) if override else _DEFAULT_KEY


def _hash_key() -> bytes:
    path = key_path()
    try:
        key = path.read_bytes()
        if len(key) >= 32:
            return key
    except FileNotFoundError:
        pass
    key = secrets.token_bytes(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive create, so two processes cannot each write a different key.
    try:
        with open(path, "xb") as f:
            f.write(key)
    except FileExistsError:
        key = path.read_bytes()
    return key


def _words(text: str) -> List[str]:
    return re.findall(r"[^\W_]+", (text or "").lower())


def clean_reason_code(code: str) -> str:
    """Only fixed, lower-case codes are stored; anything else (free text,
    which may quote the screen) becomes 'unspecified'."""
    code = (code or "").strip().lower()
    return code if code and len(code) <= 60 and _REASON_CODE.match(code) else "unspecified"


def record(
    outcome: str,
    *,
    utterance: str = "",
    intent: str = "",
    platform: str = "",
    action: str = "",
    reason_code: str = "",
    verified: Optional[bool] = None,
    workarounds: Iterable[str] = (),
    channel: str = "voice",
) -> bool:
    """Append one entry. Never raises; returns False if it could not write."""
    try:
        if outcome not in OUTCOMES:
            raise ValueError(f"unknown ledger outcome {outcome!r}")
        directory = ledger_dir()
        now = datetime.now(timezone.utc)
        with _lock:
            key = _hash_key()
            entry: Dict[str, Any] = {
                "schema": SCHEMA_VERSION,
                "id": uuid.uuid4().hex,
                "ts": now.isoformat(timespec="seconds"),
                "session": _SESSION_ID,
                "channel": channel,
                "outcome": outcome,
                "intent": str(intent or ""),
                "platform": str(platform or ""),
                "action": str(action or ""),
                "utterance_hmac": (
                    hmac.new(key, " ".join(_words(utterance)).encode("utf-8"), hashlib.sha256).hexdigest()[:24]
                    if utterance else ""
                ),
                "utterance_chars": len(utterance or ""),
                "reason": clean_reason_code(reason_code),
                "verified": verified,
                "workarounds": [clean_reason_code(str(w).replace(" ", "_")) for w in workarounds][:10],
            }
            directory.mkdir(parents=True, exist_ok=True)
            path = directory / f"{now:%Y-%m}.jsonl"
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")
        return True
    except Exception as e:  # the ledger must never break the action it records
        print(f"[Ledger] could not write entry: {e}")
        return False


def record_execution_result(intent, result) -> bool:
    """Record a UIExecutor result if the job was not (provably) done.
    Successful, checked results are not failures and are not recorded."""
    try:
        status = getattr(getattr(result, "status", None), "value", str(getattr(result, "status", "")))
        meta = getattr(result, "metadata", None) or {}
        if getattr(result, "ok", False):
            if meta.get("verified") is not None or getattr(intent, "action", "") == "read_unread":
                return False
            outcome = UNVERIFIED
        elif status == "blocked":
            outcome = BLOCKED
        elif status == "permission_denied":
            outcome = REFUSED
        else:
            outcome = FAILED
        return record(
            outcome,
            utterance=getattr(intent, "source_text", "") or "",
            intent="action",
            platform=getattr(intent, "adapter", "") or "",
            action=getattr(intent, "action", "") or "",
            # A code, never the adapter's report: reports can quote the screen.
            reason_code=f"status:{status or 'unknown'}" + (":drafted_not_sent" if meta.get("drafted") else
                                                           ":checked_false" if meta.get("verified") is False else ""),
            verified=meta.get("verified"),
        )
    except Exception as e:
        print(f"[Ledger] could not record execution result: {e}")
        return False


def read_entries(directory: Optional[Path] = None) -> List[Dict[str, Any]]:
    directory = directory or ledger_dir()
    out: List[Dict[str, Any]] = []
    for path in sorted(directory.glob("*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                out.append(json.loads(line))
    return out


def summary(entries: Optional[List[Dict[str, Any]]] = None) -> Dict[str, Any]:
    """Counts only. Classification (fixable by us vs not) happens later,
    by a person or the adapter-generation trigger, never here."""
    entries = read_entries() if entries is None else entries
    by_outcome: Dict[str, int] = {}
    by_target: Dict[str, int] = {}
    repeats: Dict[str, int] = {}
    for e in entries:
        by_outcome[e["outcome"]] = by_outcome.get(e["outcome"], 0) + 1
        target = f'{e.get("platform") or "-"}:{e.get("action") or e.get("intent") or "-"}'
        by_target[target] = by_target.get(target, 0) + 1
        if e.get("utterance_hmac"):
            repeats[e["utterance_hmac"]] = repeats.get(e["utterance_hmac"], 0) + 1
    return {
        "entries": len(entries),
        "by_outcome": dict(sorted(by_outcome.items(), key=lambda kv: -kv[1])),
        "by_target": dict(sorted(by_target.items(), key=lambda kv: -kv[1])),
        "same_request_repeated": sum(1 for n in repeats.values() if n > 1),
    }


if __name__ == "__main__":
    print(json.dumps(summary(), indent=2))
