"""Agent loop, stage 2: supervised. The owner's rule (channel row 15): opening,
navigating and reading may run; every other step is asked about just before it.
Real router and action engine; only the connectors are fake."""
import threading
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore import agent_loop
from AgentCore.intent_router import IntentRouter


class Connector:
    """Records what reaches it and reports like a real one."""
    REACHES_PEOPLE = False

    def __init__(self, seen=True, ok=True, text="Done."):
        self.calls, self.seen, self.ok, self.text = [], seen, ok, text

    def supports(self, action):
        return True

    def _do(self, name, *args):
        self.calls.append((name, *args))
        self.last_report, self.last_verified = self.text, self.seen
        return self.ok

    def __getattr__(self, name):
        if name in ("open_app", "close_app", "send_message", "calculate", "save_file", "play", "new_tab"):
            return lambda *a, **k: self._do(name, *a, *k.values())
        raise AttributeError(name)


def _talk(*replies, notepad=None, calculator=None, mode="supervised"):
    import jarvis
    from AgentCore.odav_loop import ODAVLoop
    loop = ODAVLoop()
    loop._init_modules()
    notepad, calculator = notepad or Connector(), calculator or Connector()
    loop._executor._adapters = {"text_editor": notepad, "calculator": calculator}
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
    s._stt, s._router, s._odav = STT(), IntentRouter(), loop
    s._speak, s._return_to_sleep, s._set_state = mock.Mock(), mock.Mock(), mock.Mock()
    s._pending_install = s._pending_resume = s._pending_level6_apply = s._pending_skill = None
    s._availability_rescanner = s._session_memory = s._learning = None
    with mock.patch.object(jarvis, "_ledger"), mock.patch.object(agent_loop, "mode", return_value=mode), \
            mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        s._conversation_loop(single_command=False)
    return notepad, calculator, [c.args[0] for c in s._speak.call_args_list]


NOTE = "open notepad and type patient in bed four is stable in notepad"


def test_it_is_off_until_the_owner_turns_it_on():
    assert agent_loop.mode() == "dry_run"
    n, _, spoken = _talk(NOTE, "yes", mode="dry_run")
    assert n.calls == [] and any("plan-only mode" in t for t in spoken)


def test_the_whole_job_with_a_question_before_the_writing_step():
    n, _, spoken = _talk(NOTE, "yes", "yes")
    assert [c[0] for c in n.calls] == ["open_app", "send_message"]
    assert "patient in bed four is stable" in n.calls[1]  # D34: the note used to be cut at the first "in"
    asked = [t for t in spoken if t.endswith("Say yes or no.")]
    assert len(asked) == 2 and "Shall I start?" in asked[0] and asked[1].startswith("Step 2 of 2: type")
    assert spoken[-1] == "All 2 steps are done, and each one was checked." or "All 2 steps are done, and each one was checked." in spoken


@pytest.mark.parametrize("reply", ["no", "", "cancel", "yes but later", "what"])
def test_without_a_yes_to_the_plan_nothing_runs(reply):
    n, _, spoken = _talk(NOTE, reply)
    assert n.calls == [] and any("I haven't done any of it" in t for t in spoken)


@pytest.mark.parametrize("reply", ["no", "", "stop", "wait"])
def test_without_a_yes_to_a_step_it_stops_there(reply):
    n, _, spoken = _talk(NOTE, "yes", reply)
    assert [c[0] for c in n.calls] == ["open_app"]
    assert any("not step 2" in t and "Not done: type patient in bed four is stable" in t for t in spoken)


def test_it_stops_when_a_step_could_not_be_seen():
    n, c, spoken = _talk("open notepad and then open calculator", "yes", notepad=Connector(seen=None, text="I asked for Notepad."))
    assert c.calls == [] and any("couldn't see for certain" in t and "Not done: open calculator" in t for t in spoken)
    assert not any("steps are done" in t for t in spoken)


def test_it_stops_when_a_step_failed():
    n, c, spoken = _talk("open notepad and then open calculator", "yes", notepad=Connector(ok=False, seen=False, text="Notepad didn't open."))
    assert c.calls == [] and any("Step 1 didn't work: Notepad didn't open." in t for t in spoken)


def test_an_unseen_last_step_is_not_called_done():
    _, c, spoken = _talk("open notepad and then open calculator", "yes", calculator=Connector(seen=None, text="I asked for Calculator."))
    assert len(c.calls) == 1 and not any("steps are done" in t for t in spoken)


def test_a_crash_in_one_step_stops_the_rest():
    class Crash(Connector):
        def _do(self, *a):
            raise RuntimeError("boom")
    n, c, spoken = _talk("open notepad and then open calculator", "yes", notepad=Crash())
    assert c.calls == [] and not any("steps are done" in t for t in spoken)


def test_the_words_of_a_step_are_never_read_again_as_an_order():
    n, _, _ = _talk("open notepad and type close the window and open the door in notepad", "yes", "yes")
    assert [c[0] for c in n.calls] == ["open_app", "send_message"]
    assert "close the window and open the door" in n.calls[1]


def test_calculator_gets_numbers_not_words():  # D35
    _, c, _ = _talk("open calculator and calculate twelve times eight", "yes", "yes")
    assert [x[0] for x in c.calls] == ["open_app", "calculate"]


def test_a_plan_with_an_impossible_step_asks_nothing_and_runs_nothing():
    n, _, spoken = _talk("open notepad and then fill the insurance form", "yes")
    assert n.calls == [] and any("I haven't done any of it" in t for t in spoken) and not any("Shall I start" in t for t in spoken)


def test_shutting_down_in_the_middle_stops_the_plan():
    p = agent_loop.Plan("x", [agent_loop.Step("a", "t", agent_loop.OPEN, True), agent_loop.Step("b", "t", agent_loop.OPEN, True)])
    alive = iter([True, False])
    done = []
    end = agent_loop.run(p, lambda s: done.append(s.text) or agent_loop.Done(True, True, "ok"), lambda q: True, lambda t: None, going=lambda: next(alive))
    assert done == ["a"] and "Not done: b" in end


def test_messages_to_people_are_always_asked_about():
    asked = []
    p = agent_loop.Plan("x", [agent_loop.Step("send hi to mom", "t", agent_loop.MESSAGE_PEOPLE, False)])
    agent_loop.run(p, lambda s: agent_loop.Done(True, None, "Drafted."), lambda q: asked.append(q) or True, lambda t: None)
    assert len(asked) == 2
