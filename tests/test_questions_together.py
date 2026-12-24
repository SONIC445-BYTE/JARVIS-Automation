"""Several questions in one sentence: looked up at the same time, one failure stops no other."""
import threading
import time

import pytest

from AgentCore import agent_loop as A

def _plan(*tools):
    return A.Plan("x", [A.Step(t.split(":")[-1], t, A.READ_ONLY if t[6:] in A._READ_ONLY_SKILLS else "changes something", False, free_in_auto=True) for t in tools])


def _run(plan, do, going=lambda: True):
    said = []
    end = A.run(plan, do, lambda q: True, said.append, going=going, auto=True)
    return said[1:], end


def test_at_the_same_time_and_told_in_order():
    both = threading.Barrier(3, timeout=5)  # breaks unless all three are at work together

    def do(step):
        both.wait()
        time.sleep({"weather": 0.2, "opd_who": 0.1}.get(step.text, 0))
        return A.Done(True, True, f"<{step.text}>")
    said, end = _run(_plan("skill:weather", "skill:opd_who", "skill:job_list"), do)
    assert said == ["Step 1: <weather>", "Step 2: <opd_who>", "Step 3: <job_list>"] and end == "All 3 steps are done, and each one was checked."


@pytest.mark.parametrize("bad", [A.Done(False, False, "No internet."), RuntimeError("x")])
def test_one_without_an_answer_stops_no_other_question(bad):
    def do(step):
        if step.text == "weather":
            if isinstance(bad, Exception):
                raise bad
            return bad
        return A.Done(True, True, "3 waiting.")
    said, end = _run(_plan("skill:weather", "skill:opd_who"), do)
    assert said[0].startswith("Step 1 didn't work: ") and said[1] == "Step 2: 3 waiting." and end == "I couldn't answer: weather. The rest is done."


def test_nothing_is_changed_after_a_question_without_an_answer():
    done = []

    def do(step):
        done.append(step.text)
        return A.Done(step.text != "weather", True, "...")
    said, end = _run(_plan("skill:weather", "skill:opd_who", "skill:opd_next", "skill:job_list"), do)
    assert sorted(done) == ["opd_who", "weather"] and end == "I couldn't answer: weather. I stopped there. Not done: opd_next; job_list."


def test_not_seen_for_certain_is_not_called_done():
    _, end = _run(_plan("skill:weather", "skill:opd_who"), lambda s: A.Done(True, None, "maybe"))
    assert end == "I couldn't answer: weather; opd_who."


def test_steps_that_change_something_or_use_the_screen_stay_one_after_the_other():
    now, most = [], []

    def do(step):
        now.append(1)
        most.append(len(now))
        time.sleep(0.02)
        now.pop()
        return A.Done(True, True, step.text)
    _, end = _run(_plan("skill:opd_next", "adapter:browser.search", "skill:mic_check", "skill:opd_next", "skill:weather"), do)
    assert max(most) == 1 and end.startswith("All 5")


def test_told_to_stop_between_two_answers():
    left = [True, True, False]
    said, end = _run(_plan("skill:weather", "skill:opd_who"), lambda s: A.Done(True, True, s.text), going=lambda: left.pop(0) if left else False)
    assert end.startswith("I was told to stop.") and len(said) <= 1


def test_said_in_one_sentence(monkeypatch):
    from tests.test_agent_supervised import _talk
    monkeypatch.setattr("requests.get", lambda *a, **k: (_ for _ in ()).throw(OSError("no internet")))
    _, _, spoken = _talk("start the practice list", "what's the weather in kolkata and what are my appointments", "yes")
    assert spoken[2].startswith("Step 1 didn't work") and spoken[3].startswith("Step 2: ") and spoken[4] == "I couldn't answer: what's the weather in kolkata. The rest is done.", spoken


@pytest.mark.parametrize("said,steps", [
    ("what's the weather in kolkata and what are my appointments", 2), ("what is holding bed 4 and who is next and what are my reminders", 3),
    ("who is next and what is waiting for the pharmacy", 2), ("good morning and what's the weather", 2),
    # One question, a question JARVIS has no skill for, or words to be written:
    ("what's the weather in andaman and nicobar", 1), ("what is dengue and what causes it", 1), ("what is dengue and what's the weather", 1),
    ("type what's the weather and what are my appointments in notepad", 1), ("remind me to ask what's the weather and what are my appointments", 1),
    ("note for token 3 what's the weather and what are my reminders", 1),
])
def test_only_whole_questions_are_taken_apart(said, steps):
    assert A.is_multi_step(said) == (steps > 1), A.split_steps(said)
    assert steps == 1 or len(A.split_steps(said)) == steps, A.split_steps(said)


def test_the_two_lists_open_a_window_so_they_wait_their_turn():
    assert A._questions(_plan("skill:opd_show", "skill:weather").steps, 0) == [] and A._questions(_plan("skill:board_show").steps, 0) == []


def test_escape_is_noticed_while_an_answer_is_still_on_its_way():
    began, stop = time.monotonic(), threading.Event()
    threading.Timer(0.2, stop.set).start()

    def do(step):
        time.sleep(3)
        return A.Done(True, True, step.text)
    said, end = _run(_plan("skill:weather", "skill:opd_who"), do, going=lambda: not stop.is_set())
    assert end.startswith("I was told to stop.") and said == [] and time.monotonic() - began < 1.5
