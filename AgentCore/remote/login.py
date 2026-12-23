"""Who may use JARVIS from a phone.

"Phone-number identity alone is insufficient" (blueprint 1c), so two things are
needed: the phone was paired once with a code shown on the PC's own screen, and
every session starts with a fresh six-digit code from an authenticator app.
Neither is a password typed into a chat that stays there: both work once.

  * a session ends after 10 quiet minutes, or 60 minutes at most, or "lock";
  * five wrong codes lock it: 15 minutes, then twice as long each time;
  * a code is used once, also by the right person;
  * one phone at a time. Setting up again, or "forget", makes a new key: the old
    phone, its authenticator app and any old copy of the login file are worthless.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import secrets
import struct
import threading
import time
from pathlib import Path
from typing import Any, Dict, Optional

QUIET, LONGEST, PAIRING = 10 * 60, 60 * 60, 5 * 60
TRIES, LOCKED = 5, 15 * 60
STEP = 30


def store() -> Path:
    return Path(os.environ.get("JARVIS_REMOTE_DIR") or Path.home() / ".jarvis" / "remote")


def one_time_code(secret: bytes, counter: int) -> str:
    """RFC 4226 / 6238, what every authenticator app does."""
    h = hmac.new(secret, struct.pack(">Q", counter), hashlib.sha1).digest()
    at = h[-1] & 15
    return f"{(struct.unpack('>I', h[at:at + 4])[0] & 0x7FFFFFFF) % 1_000_000:06d}"


def _new_key_in_the_keyring() -> bytes:
    import keyring
    key = secrets.token_bytes(32)
    keyring.set_password("jarvis", "remote_access_key", base64.b64encode(key).decode())  # where secure_key looks
    return key


class Login:
    def __init__(self, folder: Optional[Path] = None, now=time.time, new_key=_new_key_in_the_keyring):
        from AgentCore.secure_key import resolve_key
        self._new_key = new_key
        self._key = resolve_key("remote_access", "JARVIS_REMOTE_KEY")
        self._file, self._now, self._lock = (folder or store()) / "login.json", now, threading.RLock()
        self._until = self._opened = 0.0

    @property
    def secret(self) -> bytes:
        """For the authenticator app. Made from the key in Windows' own store."""
        return hmac.new(self._key, b"authenticator", hashlib.sha256).digest()[:20]

    def setup_key(self) -> str:
        return base64.b32encode(self.secret).decode()

    # -- what is remembered, signed so that nobody can pair a phone by editing it
    def _sign(self, about: Dict[str, Any]) -> str:
        return hmac.new(self._key, json.dumps(about, sort_keys=True).encode(), hashlib.sha256).hexdigest()

    def _load(self) -> Dict[str, Any]:
        try:
            saved = json.loads(self._file.read_text(encoding="utf-8"))
            if hmac.compare_digest(saved["hmac"], self._sign(saved["about"])):
                return saved["about"]
        except FileNotFoundError:
            return {}
        except (OSError, ValueError, KeyError, TypeError):
            pass
        return {"locked_until": self._now() + LOCKED}  # unreadable or changed: nobody is paired, and no guessing

    def _save(self, about: Dict[str, Any]) -> None:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        new = self._file.with_suffix(".new")
        new.write_text(json.dumps({"about": about, "hmac": self._sign(about)}), encoding="utf-8")
        os.replace(new, self._file)

    # -- pairing, only ever started at the PC
    def start_pairing(self) -> str:
        """The code to show on the PC's screen, never spoken or sent."""
        with self._lock:
            code = f"{secrets.randbelow(10 ** 8):08d}"
            about = self._load()
            about.update(pairing=hashlib.sha256(self._key + code.encode()).hexdigest(), pairing_until=self._now() + PAIRING, pairing_tries=0)
            about.pop("locked_until", None)
            about.pop("person", None)  # the old phone is out from this moment
            self.close()
            self._save(about)
            return code

    def pair(self, person: int, code: str) -> bool:
        with self._lock:
            about = self._load()
            if not about.get("pairing") or self._now() > about["pairing_until"]:
                return False
            right = hmac.compare_digest(about["pairing"], hashlib.sha256(self._key + code.strip().encode()).hexdigest())
            about["pairing_tries"] = about.get("pairing_tries", 0) + 1
            if right:
                about = {"person": int(person), "last_counter": about.get("last_counter", 0)}
                self.close()
            elif about["pairing_tries"] >= TRIES:
                about.pop("pairing")
            self._save(about)
            return right

    def is_paired(self, person: int) -> bool:
        return self._load().get("person") == int(person)

    def forget(self) -> None:
        """Nobody is paired, and nothing from before works any more."""
        with self._lock:
            self.close()
            self._key = self._new_key()
            self._save({})

    # -- sessions
    def locked_for(self) -> int:
        return max(0, int(self._load().get("locked_until", 0) - self._now()))

    def open(self, person: int, code: str) -> bool:
        """A six-digit code from the authenticator app."""
        with self._lock:
            about = self._load()
            if about.get("person") != int(person) or about.get("locked_until", 0) > self._now():
                return False
            here = int(self._now() // STEP)
            for counter in (here, here - 1, here + 1):
                if counter > about.get("last_counter", 0) and hmac.compare_digest(one_time_code(self.secret, counter), code.strip()):
                    about.update(last_counter=counter, wrong=0, locks=0)
                    self._save(about)
                    self._opened = self._now()
                    self._until = self._opened + QUIET
                    return True
            about["wrong"] = about.get("wrong", 0) + 1
            if about["wrong"] >= TRIES:
                about["locks"] = about.get("locks", 0) + 1
                about.update(wrong=0, locked_until=self._now() + LOCKED * 2 ** min(about["locks"] - 1, 6))
                self.close()
            self._save(about)
            return False

    def is_open(self, person: int) -> bool:
        """Also keeps the session going: call it once for each message."""
        with self._lock:
            now = self._now()
            if not (self._opened <= now < min(self._until, self._opened + LONGEST)) or not self.is_paired(person):
                self.close()
                return False
            self._until = now + QUIET
            return True

    def close(self) -> None:
        self._until = self._opened = 0.0
