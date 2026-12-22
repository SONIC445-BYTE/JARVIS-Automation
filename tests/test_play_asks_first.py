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


def _asked(said):
    got = IntentRouter().classify(said)
    assert "resolved_intent" not in got.extracted_entities, "it would run without a question"
    return got


@pytest.mark.parametrize("said,query", [
    ("play despacito", "despacito"), ("Please play Dancing in the Dark.", "Dancing in the Dark"),
    ("play what asha devi sent me", "what asha devi sent me"), ("play the ultrasound of asha devi", "the ultrasound of asha devi"),
    ("play music on apple music please", "music on apple music"), ("jarvis, play close to you", "close to you"),
    # an app's name or a command word inside the title (review M1, F1)
    ("play tweet asha devi is sick", "tweet asha devi is sick"), ("play a google search for asha devi", "a google search for asha devi"),
    ("play the youtube video asha sent me", "the youtube video asha sent me"),
    ("play what asha sent me on her youtube channel", "what asha sent me on her youtube channel"),
    # titles that lost words (review of 9a85334b)
    ("play please please please", "please please please"), ("play here and now", "here and now"),
    ("play walking on the line", "walking on the line"), ("ok play despacito", "despacito"), ("Okay, please play despacito", "despacito"),
    ("play despacito and open whatsapp", "despacito and open whatsapp"), ("play the notepad song", "the notepad song"),
])
def test_play_with_no_app_becomes_a_question(said, query):
    got = _asked(said)
    assert got.handler == "ask_to_play" and got.extracted_entities["site"] == "YouTube"
    play = got.extracted_entities["play"]
    assert (play.adapter, play.action, play.message) == ("youtube", "play", query)


TITLES = ["close to you", "quit playing games with my heart", "open your eyes", "start me up", "search and destroy",
          "exit music for a film", "the notepad song", "send me an angel", "type o negative", "close tab"]


@pytest.mark.parametrize("app,key", [("youtube", "youtube"), ("spotify", "spotify"), ("my spotify", "spotify")])
@pytest.mark.parametrize("title", TITLES + ["lofi", "songs from the movie"])
def test_a_named_app_plays_that_title_and_nothing_else(app, key, title):
    intent = IntentRouter().classify(f"play {title} on {app}").extracted_entities["resolved_intent"]
    assert (intent.adapter, intent.action, intent.message) == (key, "play", title)


def test_an_app_that_cannot_play_is_refused():
    got = _asked("play the voice note on whatsapp")
    assert "can't play things in whatsapp" in got.extracted_entities["gate_result"].message


def test_without_chrome_it_says_so_instead_of_asking():
    with mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=False):
        for said in ("play despacito", "play despacito on youtube"):
            assert _asked(said).handler == "action_not_installed"


@pytest.mark.parametrize("title", TITLES)
def test_a_yes_runs_play_and_only_play(title):
    """The real router and action engine; only the YouTube connector is fake."""
    from AgentCore.odav_loop import ODAVLoop
    loop = ODAVLoop()
    loop._init_modules()
    youtube = mock.Mock(REACHES_PEOPLE=False)

    def play(target, message):
        youtube.last_report, youtube.last_verified = "I opened the YouTube video: x.", True
        return True
    youtube.play.side_effect = play
    loop._executor._adapters = {"youtube": youtube}
    s, spoken, _ = _turns(f"play {title}", "yes", engine=loop)
    assert [c[0] for c in youtube.method_calls if c[0] in ("play", "open_app", "close_app", "send_message")] == ["play"]
    assert title in str(youtube.play.call_args) and "I opened the YouTube video: x." in spoken


def _turns(*replies, engine=None):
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
    s._odav = engine or mock.Mock()
    if engine is None:
        s._odav.run_intent.return_value = SimpleNamespace(success=True, message="I opened the YouTube video: x.", blocked=False)
    with mock.patch.object(jarvis, "_ledger") as ledger:
        s._conversation_loop(single_command=False)
    return s, [c.args[0] for c in s._speak.call_args_list], ledger


def test_nothing_is_sent_before_the_yes():
    s, spoken, _ = _turns("play what asha devi sent me", "no")
    assert any("Search YouTube for 'what asha devi sent me'?" in t and "sends those words" in t for t in spoken)
    s._odav.execute.assert_not_called()
    s._odav.run_intent.assert_not_called()
    assert "Okay, I didn't do it." in spoken


@pytest.mark.parametrize("reply", ["please don't", "who is this", "yes but later"])
def test_only_a_clear_yes_counts(reply):
    s, _, _ = _turns("play what asha devi sent me", reply)
    s._odav.run_intent.assert_not_called()


def test_a_yes_plays_it_once():
    s, spoken, ledger = _turns("play despacito", "yes")
    s._odav.run_intent.assert_called_once()
    assert "I opened the YouTube video: x." in spoken
    ledger.assert_not_called()  # the action engine keeps its own entry


def test_the_agent_plan_does_not_claim_it():
    p = agent_loop.plan("open notepad and then play what asha devi sent me", IntentRouter())
    assert not p.ok and "which app" in p.problem


def test_spotify_without_chrome_never_offers_the_wrong_install():
    from AgentCore.resolution_gate import WINGET_IDS
    assert WINGET_IDS["spotify"] is None  # its connector works in Chrome


def test_a_plain_ok_is_still_only_an_ok():
    assert IntentRouter().classify("ok").handler != "ask_to_play"
    assert "resolved_intent" not in IntentRouter().classify("okay do it").extracted_entities
