"""Carries messages between a Telegram bot and the gate. It decides nothing.

JARVIS asks Telegram for new messages; nothing on the internet can reach this PC,
no port is opened. The bot's token is a password: it is kept in Windows' own
store, and since it is part of every address, no error text is ever printed.
Each message is counted as handled BEFORE it is acted on: after a crash it is
lost, never done twice.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from .gate import Asked, Gate
from .login import store

_SERVICE, _NAME = "JARVIS", "telegram_bot_token"


def token() -> str:
    try:
        import keyring
        return keyring.get_password(_SERVICE, _NAME) or ""
    except Exception as e:
        print(f"[Remote] can't read the bot's token: {type(e).__name__}")
        return ""


def keep_token(value: str) -> None:
    import keyring
    keyring.set_password(_SERVICE, _NAME, value)


def enabled() -> bool:
    try:
        import yaml
        flag = Path(__file__).resolve().parents[2] / "feature_flags" / "remote_access.yaml"
        return (yaml.safe_load(flag.read_text(encoding="utf-8")) or {}).get("enabled") is True
    except Exception:
        return False


def _http(method: str, about: dict, key: str, wait: float) -> dict:
    import requests
    r = requests.post(f"https://api.telegram.org/bot{key}/{method}", json=about, timeout=wait, allow_redirects=False)
    answer = r.json()
    if r.status_code != 200 or not answer.get("ok"):
        raise ConnectionError(f"answer {r.status_code}")
    return answer["result"]


class Telegram:
    def __init__(self, gate: Gate, key: str, http: Callable = _http, folder: Optional[Path] = None):
        self.gate, self._key, self._http = gate, key, http
        # The web library writes every address into its log when detailed logging is
        # on, and the token is part of the address.
        logging.getLogger("urllib3.connectionpool").addFilter(lambda r: not key or key not in r.getMessage())
        self._place = (folder or store()) / "next_message.json"
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None

    def _next(self) -> int:
        try:
            return int(json.loads(self._place.read_text(encoding="utf-8"))["next"])
        except (OSError, ValueError, KeyError, TypeError):
            return 0

    def _done_up_to(self, number: int) -> None:
        self._place.parent.mkdir(parents=True, exist_ok=True)
        new = self._place.with_suffix(".new")
        new.write_text(json.dumps({"next": number + 1}), encoding="utf-8")
        os.replace(new, self._place)

    def once(self, wait: int = 50) -> int:
        """One round: fetch, answer. Returns how many messages came."""
        got = self._http("getUpdates", {"offset": self._next(), "timeout": wait, "allowed_updates": ["message"]}, self._key, wait + 10)
        for update in got:
            self._done_up_to(int(update["update_id"]))
            m = update.get("message") or {}
            sender, chat = m.get("from") or {}, m.get("chat") or {}
            if not isinstance(sender.get("id"), int) or sender.get("is_bot") or not isinstance(m.get("text"), str) or "forward_origin" in m:
                continue
            say = self.gate.answer(Asked(sender["id"], chat.get("type") == "private" and chat.get("id") == sender["id"], m["text"], float(m.get("date", 0))))
            if say:
                self._http("sendMessage", {"chat_id": sender["id"], "text": say}, self._key, 20)
        return len(got)

    def _run(self) -> None:
        pause = 5
        while not self._stop.is_set():
            try:
                self.once()
                pause = 5
            except Exception as e:
                print(f"[Remote] no connection to Telegram: {type(e).__name__}")  # never the text: it holds the token
                self._stop.wait(pause)
                pause = min(pause * 2, 300)

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True, name="remote")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
