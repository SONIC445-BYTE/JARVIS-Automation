"""The code-writing part is off, one switch says so, and no word starts it by accident (task 2 of the owner's list)."""
import threading
from types import SimpleNamespace
from unittest import mock

import pytest
import yaml

import jarvis
from AgentCore import code_writing, own_files
from AgentCore.intent_router import IntentRouter
from AgentCore.level6 import orchestrator
from AgentCore.level6.orchestrator import Level6Coordinator, PendingLevel6Apply

CODE = ["refactor the login function", "write a python script that renames files", "fix the bug in main.py",
        "create a file called notes.py", "implement a timer", "generate code for a timer"]
OTHER = ["fix the printer", "debug yourself", "open prefix", "open the architect app", "remind me to fix the iv line at 5",
         "level 6 fix the reminder bug", "type debug notes in notepad", "fix the appointment of bed 3", "fix your own code"]


def service(*said):
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s.state, s._state_lock, s._running = jarvis.JarvisState.LISTEN, threading.Lock(), True
    s._last_activity, s.COMMAND_TIMEOUT = jarvis.time.time(), 0.3
    said = list(said)
    s._stt = SimpleNamespace(listen_once=lambda timeout=8.0, answer=False: said.pop(0) if said else None)
    s._speak, s._return_to_sleep = mock.Mock(), mock.Mock()
    s._pending_install = s._pending_level6_apply = s._pending_resume = s._learning = s._llm = None
    s._router = IntentRouter()
    return s


def spoken(s):
    return " ".join(str(c.args[0]) for c in s._speak.call_args_list if c.args)


@pytest.fixture
def engine(monkeypatch):
    """Notes every start of the code-writing part, and does nothing."""
    started = []

    class Engine:
        def __init__(self, *a, **k):
            pass

        def handle_request(self, text, context):
            started.append(text)
            return {"status": "failed", "risk_score": 0.0}
    monkeypatch.setattr(orchestrator, "Level6Coordinator", Engine)
    monkeypatch.delattr(jarvis, "LEVEL6_ENGINE", raising=False)
    monkeypatch.setattr(jarvis, "CODE_ENGINE", None)
    yield started
    vars(jarvis).pop("LEVEL6_ENGINE", None)


@pytest.fixture
def switch(tmp_path, monkeypatch):
    flag = tmp_path / "flag.yaml"
    flag.write_text("enabled: true\n")
    monkeypatch.setattr(code_writing, "FLAG_FILE", flag)
    return flag


def test_it_is_off_and_every_file_says_so():
    flags = own_files.ROOT / "feature_flags"
    assert code_writing.is_on() is False
    assert yaml.safe_load((flags / "level6_engine.yaml").read_text(encoding="utf-8"))["enabled"] is False
    other = yaml.safe_load((flags / "code_engine.yaml").read_text(encoding="utf-8"))
    assert other["enabled"] is False and other["auto_write"] is False
    c = Level6Coordinator(str(flags / "level6_engine.yaml"))
    c.metrics.log_request_start = lambda *_: pytest.fail("it is off and still writes to the disk")
    assert c.handle_request("refactor x", {})["status"] == "disabled"


@pytest.mark.parametrize("text", ["enabled: 'true'", "enabled: 1", "enabled: yes please", "mode: autonomous", "", "- enabled", "{", "enabled:"])
def test_only_a_plain_true_switches_it_on(switch, text):
    assert code_writing.is_on() is True
    switch.write_text(text)
    assert code_writing.is_on() is False
    switch.unlink()
    assert code_writing.is_on() is False


@pytest.mark.parametrize("order", CODE)
def test_an_order_about_code_gets_an_honest_answer(engine, order):
    s = service(order)
    s._conversation_loop(single_command=True)
    assert engine == [] and code_writing.OFF_MESSAGE in spoken(s)


@pytest.mark.parametrize("order", OTHER)
def test_a_word_alone_never_starts_it_even_when_it_is_on(engine, switch, order):
    s = service(order)
    s._router.skills = None
    with mock.patch("onboarding.persist_pending_state"), mock.patch.object(s, "_try_start_menu", return_value=False, create=True):
        s._conversation_loop(single_command=True)
    assert engine == []


def test_switched_on_an_order_about_code_starts_it(engine, switch):
    s = service(CODE[0])
    s._conversation_loop(single_command=True)
    assert engine == [CODE[0]] and code_writing.OFF_MESSAGE not in spoken(s)


def test_a_failure_while_it_is_on_is_not_called_switched_off(engine, switch, monkeypatch):
    monkeypatch.setattr(orchestrator.Level6Coordinator, "handle_request", mock.Mock(side_effect=RuntimeError("x")))
    s = service(CODE[0])
    s._conversation_loop(single_command=True)
    assert "Nothing was changed" in spoken(s) and code_writing.OFF_MESSAGE not in spoken(s)


def test_a_yes_after_it_was_switched_off_changes_nothing(tmp_path, switch, monkeypatch):
    switch.write_text(f"enabled: true\nsandbox_base_path: '{(tmp_path / 'box').as_posix()}'\nlog_path: '{(tmp_path / 'm.jsonl').as_posix()}'\n")
    c = Level6Coordinator(str(switch))
    (tmp_path / "in").mkdir(), (tmp_path / "mine").mkdir()
    (tmp_path / "in" / "a.py").write_text("x = 1")
    monkeypatch.setattr(jarvis, "LEVEL6_ENGINE", c, raising=False)
    s = service()
    s._pending_level6_apply = PendingLevel6Apply("r", [{"type": "create_file", "target": "a.py"}], str(tmp_path / "in"), str(tmp_path / "mine"))
    switch.write_text("enabled: false\n")
    assert s._handle_level6_apply_confirmation("yes") == code_writing.OFF_MESSAGE
    assert not list((tmp_path / "mine").iterdir())
