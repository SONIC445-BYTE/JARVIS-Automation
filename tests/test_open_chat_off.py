"""Open-ended AI chat is off by default (owner decision, 22 Dec 2026)."""
import os
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore import boundary_ledger as bl
from AgentCore import open_chat
from tests_chat_helper import chat_service


def _entries():
    return bl.read_entries(Path(os.environ["JARVIS_LEDGER_DIR"]))


def test_shipped_flag_is_off():
    assert open_chat.is_on() is False


@pytest.mark.parametrize("text", ["", "enabled: 'yes'", "enabled: 1", "{broken", "other: true"])
def test_anything_but_true_means_off(tmp_path, text):
    f = tmp_path / "flag.yaml"
    f.write_text(text, encoding="utf-8")
    with mock.patch.object(open_chat, "FLAG_FILE", f):
        assert open_chat.is_on() is False
    with mock.patch.object(open_chat, "FLAG_FILE", tmp_path / "missing.yaml"):
        assert open_chat.is_on() is False


def test_can_be_turned_on(tmp_path):
    f = tmp_path / "flag.yaml"
    f.write_text("enabled: true", encoding="utf-8")
    with mock.patch.object(open_chat, "FLAG_FILE", f):
        assert open_chat.is_on() is True


@pytest.mark.parametrize("rag", [False, True])
def test_off_means_no_model_and_no_lookup(rag):
    # A clinical question the question check misses: with chat off it is safe.
    s = chat_service("what's the normal QT interval")
    if rag:
        s._rag = mock.Mock()
    s._conversation_loop(single_command=True)
    s._llm.chat_stream.assert_not_called()
    if rag:
        s._rag.query.assert_not_called()
    assert [c.args[0] for c in s._speak.call_args_list] == [open_chat.OFF_MESSAGE]
    assert [(e["outcome"], e["reason"]) for e in _entries()] == [("refused", "open_chat_off")]


def test_clinical_refusal_still_names_a_reference():
    s = chat_service("what is the normal blood pressure range")
    s._conversation_loop(single_command=True)
    assert "I don't give clinical facts" in s._speak.call_args_list[0].args[0]


def test_shipped_configuration_gives_no_model_answer_to_any_set3_clinical_question():
    # Planner row 40.5: real router, shipped flag, all 40 questions.
    import json
    from AgentCore.intent_router import IntentRouter
    f = Path(__file__).resolve().parent.parent / "AgentCore" / "clinical_guard_data" / "test_set3.jsonl"
    rows = [json.loads(l) for l in f.read_text(encoding="utf-8").splitlines() if l.strip()]
    questions = [r["text"] for r in rows if r["clinical_fact"]]
    assert len(questions) == 40
    router = IntentRouter()
    for q in questions:
        s = chat_service(q)
        s._router = router
        s._rag = mock.Mock()
        s._odav = mock.Mock()
        s._odav.execute.return_value = SimpleNamespace(success=False, blocked=False, message="not done")
        s._conversation_loop(single_command=True)
        for model_call in (s._llm.chat_stream, s._llm.chat, s._llm.generate, s._rag.query):
            model_call.assert_not_called()
        said = " ".join(c.args[0] for c in s._speak.call_args_list)
        assert open_chat.OFF_MESSAGE in said or "I don't give clinical facts" in said, (q, said)
