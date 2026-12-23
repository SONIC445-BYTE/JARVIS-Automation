""""Save it", "close it": the app JARVIS worked in a moment ago. Real router and
action engine; only the connectors are fake."""
import time

import pytest

from AgentCore import followup
from tests.test_agent_supervised import Connector, _talk


def _last(name="notepad", ago=0.0):
    return followup.App(name, time.monotonic() - ago)


@pytest.mark.parametrize("said,means", [
    ("close it", "close notepad"), ("please close this now", "close notepad"), ("Save it, please", ""), ("save it please", "save notepad"), ("can you save that for me", "save notepad"),
    ("type the patient is stable", "type the patient is stable in notepad"), ("write bp one twenty over eighty", "write bp one twenty over eighty"), ("type fever in it", "type fever in notepad"),
    ("press ok in it", "press ok in notepad"),
])
def test_it_is_the_last_app(said, means):
    got = followup.order(said, _last())
    assert got == (means if not means.startswith("write") else "type bp one twenty over eighty in notepad")


@pytest.mark.parametrize("said", [
    "type 2 diabetes treatment", "type two respiratory failure", "type hello in word", "write a letter to the dean", "close the wound", "close the window", "is it closed", "save it for later", "save the patient", "type down syndrome",
    "open it", "delete it", "send it to mom", "close it and open paint", "it", "", "what is it", "type ii error",
])
def test_other_words_stay_as_they_were(said):
    assert followup.order(said, _last()) == ""


def test_only_for_three_minutes_and_only_after_an_app():
    assert followup.order("save it", None) == followup.order("save it", _last(ago=181)) == "" and followup.order("save it", _last(ago=170)) == "save notepad"
    assert followup.order("type hello there", _last("whatsapp")) == ""  # words for a person are never guessed into a chat
    assert followup.used("") is None and followup.used("Notepad").name == "notepad"


def test_a_note_in_four_sentences():
    n, _, spoken = _talk("open notepad", "type the patient is stable", "save it", "close it", "yes")
    assert [c[0] for c in n.calls] == ["open_app", "send_message", "save_file", "close_app"]
    assert "the patient is stable" in n.calls[1] and spoken[-1] and "Close Notepad? Say yes or no." in spoken


def test_closing_it_needs_a_yes_and_ends_the_memory():
    n, _, spoken = _talk("open notepad", "close it", "no", "save it")
    assert [c[0] for c in n.calls] == ["open_app", "save_file"] and "Okay, I didn't do it." in spoken
    n, _, spoken = _talk("open notepad", "close it", "yes", "save it")
    assert [c[0] for c in n.calls] == ["open_app", "close_app"]  # nothing is left to save


def test_an_app_that_did_not_open_is_not_it():
    n, _, _ = _talk("open notepad", "save it", notepad=Connector(ok=False, text="Notepad didn't open."))
    assert [c[0] for c in n.calls] == ["open_app"]


def test_the_last_app_of_a_job_counts_too():
    n, _, _ = _talk("open notepad and type fever in notepad", "yes", "yes", "save it")
    assert [c[0] for c in n.calls] == ["open_app", "send_message", "save_file"]


def test_the_newest_app_wins():
    n, c, spoken = _talk("open notepad", "open calculator", "close it", "yes")
    assert [x[0] for x in n.calls] == ["open_app"] and [x[0] for x in c.calls] == ["open_app", "close_app"] and "Close Calculator? Say yes or no." in spoken


def _talk_with_ears(*turns):
    """Each turn: the sentence, or (sentence, doubt, the quick ear's words)."""
    import jarvis
    from unittest import mock
    real = jarvis.PersistentWakeService._conversation_loop
    ears = {t[0]: t[1:] for t in turns if isinstance(t, tuple)}

    def loop(self, *a, **k):
        listen, now = self._stt.listen_once, [None]

        def heard(*x, **y):
            now[0] = listen(*x, **y)
            return now[0]
        self._stt.listen_once = heard
        self._stt.take_doubt = lambda: ears.get(now[0], (None, None))[0]
        self._stt.take_numbers = lambda: (ears.get(now[0], (None, None))[1] or "").split() or None
        return real(self, *a, **k)
    with mock.patch.object(jarvis.PersistentWakeService, "_conversation_loop", loop):
        return _talk(*[t[0] if isinstance(t, tuple) else t for t in turns])


def test_a_note_without_an_app_gets_the_same_questions_about_names_and_doses():
    """Else "type ..." after "open notepad" would write what only one ear heard."""
    from WakeService.second_ear import Doubt
    dose = "type give digoxin 0.25 mg"
    n, _, spoken = _talk_with_ears("open notepad", (dose, None, "type give digoxin zero point one two five milligrams"), "no", "yes")
    assert "give digoxin 0.125 mg" in str(n.calls) and "0.25" not in str(n.calls) and any("check the numbers" in t for t in spoken)
    name = "type give gifts of three excellent"
    doubt = Doubt("type give".split(), "gifts of three excellent".split(), [], ["ceftriaxone"], False)
    n, _, spoken = _talk_with_ears("open notepad", (name, doubt, name.replace("three", "-")), "yes")
    assert "give ceftriaxone" in str(n.calls) and "gifts" not in str(n.calls)
