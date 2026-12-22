"""Review S1 (22 Dec 2026): "play what Asha Devi sent me" was searched on YouTube,
so a person's name left the PC. With no app named, JARVIS now asks first."""
import threading
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore import agent_loop
from AgentCore.intent_router import IntentRouter


@pytest.fixture(autouse=True)
def every_app_is_installed():
    with mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        yield


@pytest.mark.parametrize("said,query", [
    ("play despacito", "despacito"), ("Please play Dancing in the Dark.", "Dancing in the Dark"),
    ("play what asha devi sent me", "what asha devi sent me"), ("play the ultrasound of asha devi", "the ultrasound of asha devi"),
    ("play music on apple music please", "music on apple music please"),
])
def test_play_with_no_app_becomes_a_question(said, query):
    got = IntentRouter().classify(said)
    assert got.handler == "ask_youtube" and got.extracted_entities["query"] == query
    assert "resolved_intent" not in got.extracted_entities


@pytest.mark.parametrize("said,app", [("play lofi on youtube", "youtube"), ("play lofi on spotify", "spotify")])
def test_a_named_app_needs_no_question(said, app):
    assert IntentRouter().classify(said).extracted_entities["resolved_intent"].adapter == app


def _turns(*replies):
    import jarvis
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s.state, s._state_lock, s._running = jarvis.JarvisState.LISTEN, threading.Lock(), True
    s._last_activity = jarvis.time.time()
    queue = list(replies)

    class STT:
        def listen_once(self, *a, **k):
            if not queue:
                s._running = False
                return ""
            return queue.pop(0)
    s._stt, s._router = STT(), IntentRouter()
    s._speak, s._return_to_sleep, s._set_state = mock.Mock(), mock.Mock(), mock.Mock()
    s._pending_install = s._pending_resume = s._pending_level6_apply = s._pending_skill = None
    s._availability_rescanner = s._session_memory = s._learning = None
    s._odav = mock.Mock()
    s._odav.execute.return_value = SimpleNamespace(success=True, message="I opened the YouTube video: x.", blocked=False)
    with mock.patch.object(jarvis, "_ledger") as ledger:
        s._conversation_loop(single_command=False)
    return s, [c.args[0] for c in s._speak.call_args_list], ledger


def test_nothing_is_sent_before_the_yes():
    s, spoken, _ = _turns("play what asha devi sent me", "no")
    assert any("Search YouTube for 'what asha devi sent me'?" in t and "sends those words" in t for t in spoken)
    s._odav.execute.assert_not_called()
    assert "Okay, I didn't do it." in spoken


@pytest.mark.parametrize("reply", ["please don't", "who is this", "yes but later"])
def test_only_a_clear_yes_counts(reply):
    s, _, _ = _turns("play what asha devi sent me", reply)
    assert all("youtube" not in str(c) for c in s._odav.execute.call_args_list)


def test_a_yes_plays_it_once():
    s, spoken, ledger = _turns("play despacito", "yes")
    s._odav.execute.assert_called_once_with("play despacito on youtube")
    assert "I opened the YouTube video: x." in spoken
    ledger.assert_not_called()  # the action engine keeps its own entry


def test_the_agent_plan_does_not_claim_it():
    p = agent_loop.plan("open notepad and then play what asha devi sent me", IntentRouter())
    assert not p.ok
