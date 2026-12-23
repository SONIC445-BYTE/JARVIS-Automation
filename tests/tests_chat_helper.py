"""A PersistentWakeService wired to fakes, hearing one chat utterance."""
from types import SimpleNamespace
from unittest import mock


def chat_service(utterance):
    from test_clinical_fact_guard import _service
    s = _service()
    heard = [utterance]
    s._stt = SimpleNamespace(listen_once=lambda timeout=8.0, answer=False: heard.pop(0) if heard else None)
    return s
