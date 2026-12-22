"""The console line each connector writes about what it is doing. Not the audit
trail (AgentCore/audit_trail.py), which is the record."""
from __future__ import annotations

import logging
from typing import Any, Dict


class ActionLogger:
    def __init__(self):
        self._logger = logging.getLogger("jarvis.automation")
        if not self._logger.handlers:
            handler = logging.StreamHandler()
            handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
            self._logger.addHandler(handler)
        self._logger.setLevel(logging.INFO)

    def info(self, payload: Dict[str, Any]) -> None:
        self._logger.info("%s", payload)
