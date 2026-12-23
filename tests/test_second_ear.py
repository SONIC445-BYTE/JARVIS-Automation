"""The second listening may raise a question about a name. It never changes a word."""
import threading
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore import vocabulary
from AgentCore.intent_router import IntentRouter
from WakeService import second_ear as se
from WakeService.second_ear import Doubt, Word

LISTED = vocabulary.listen_for()


def _line(text, sure=0.7, start=0.0):
    out = []
    for w in text.split():
        long = 0.06 * len(w) + 0.1
        out.append(Word(w, start, start + long, sure))
        start += long
    return out


def _spread(text, a, b, sure=0.7):
    """Words shared evenly over the time from a to b."""
    ws = text.split()
    step = (b - a) / len(ws)
    return [Word(w, a + i * step, a + (i + 1) * step, sure) for i, w in enumerate(ws)]


def _pair(before, said, name, after, sure=0.7):
    x = _line(before, 1.0)
    t = x[-1].end if x else 0
    tail = _line(after, 1.0, t + 1.2)
    return [*x, *_spread(said, t, t + 1.2, sure), *tail], [*x, *_spread(name, t, t + 1.2), *tail]


def test_the_case_it_was_built_for():
    first, second = _pair("type give", "gifts of three excellent", "ceftriaxone", "today in notepad")
    d = se.doubt(first, [second], LISTED)
    assert d.options[0] == "ceftriaxone" and d.with_word("ceftriaxone") == "type give ceftriaxone today in notepad"


def test_a_sure_but_wrong_medicine_still_offers_the_right_one():
    # Heard as cephalexin with 0.99 certainty when the voice said ceftriaxone.
    first, second = _pair("type give", "sift reaction", "cephalexin", "today in notepad")
    d = se.doubt(first, [second], LISTED)
    assert d.options[0] == "cephalexin" and "ceftriaxone" in d.options
    assert "One, cephalexin." in d.question() and "none" in d.question()


def test_no_question_when_both_ears_agree_or_nothing_is_listed():
    first, second = _pair("type give", "paracetamol", "paracetamol", "today")
    assert se.doubt(first, [second], LISTED) is None
    assert se.doubt(_line("open the door"), [_line("open the door")], LISTED) is None
    assert se.doubt([], [], LISTED) is None


def test_a_name_the_model_cannot_pronounce_is_heard_by_its_sound():
    listed = {**LISTED, "jhargram": {"kind": "place", "known": 40, "as": ["jar gram", "john graham"]}}
    first, second = _pair("search for", "jargon", "jar gram", "on google")
    d = se.doubt(first, [second], listed)
    assert d.options == ["jhargram"] and d.with_word("jhargram") == "search for jhargram on google"


def test_one_sound_that_may_mean_two_names_offers_both():
    listed = {"rampur": {"kind": "place", "known": 40, "as": ["ram poor"]}, "rajpur": {"kind": "place", "known": 40, "as": ["ram poor"]}}
    first, second = _pair("search for", "ram pour", "ram poor", "on google")
    assert se.doubt(first, [second], listed).options == ["rampur", "rajpur"]


def test_an_order_word_is_not_a_disease():
    first, second = _pair("", "type please", "diabetes", "bring the file")
    assert se.doubt(first, [second], LISTED) is None


@pytest.mark.parametrize("reply,choice", [("one", "cephalexin"), ("number two", "ceftriaxone"), ("the third", "cefotaxime"),
                                          ("ceftriaxone", "ceftriaxone"), ("yes", None), ("no", None), ("", None), ("one or two", None),
                                          ("none", None), ("yes the first one maybe", None)])
def test_only_a_clear_choice_counts(reply, choice):
    assert Doubt([], ["x"], [], ["cephalexin", "ceftriaxone", "cefotaxime"]).answer(reply) == choice


@pytest.mark.parametrize("reply,choice", [("yes", "furosemide"), ("yes please", "furosemide"), ("no", None), ("yes but later", None), ("one", None)])
def test_a_single_name_needs_a_plain_yes(reply, choice):
    assert Doubt([], ["x"], [], ["furosemide"]).answer(reply) == choice


def test_every_medicine_and_only_near_or_famous_places():
    kinds = {k: [w for w, a in LISTED.items() if a["kind"] == k] for k in ("medicine", "place")}
    assert len(kinds["medicine"]) > 2500 and 300 < len(kinds["place"]) < 1500
    assert "jhargram" in LISTED and "mumbai" in LISTED and "voglibose" in LISTED
    assert len(vocabulary.words()) > 12000  # all of India stays in the dictionary itself
    assert "jhargram" in vocabulary.words()


def test_times_start_again_for_every_sentence():
    ear = SimpleNamespace(Reset=lambda: None, AcceptWaveform=lambda s: False)
    t = se.Timed(ear)
    t.begin()
    t.accept(b"\0" * 32000)  # one second
    t.begin()
    assert t.words({"result": [{"word": "a", "start": 1.5, "end": 1.75}]})[0].start == 0.5


# ---- in the conversation
def _talk(heard, unsure, *replies, sure=False):
    import jarvis
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s.state, s._state_lock, s._running = jarvis.JarvisState.LISTEN, threading.Lock(), True
    s._last_activity = jarvis.time.time()
    queue, doubts = [heard, *replies], [unsure]

    class STT:
        def listen_once(self, *a, **k):
            if not queue:
                s._running = False
                return ""
            return queue.pop(0)

        def take_doubt(self):
            return doubts.pop(0) if doubts else None
    s._stt, s._router = STT(), IntentRouter()
    s._speak, s._return_to_sleep, s._set_state = mock.Mock(), mock.Mock(), mock.Mock()
    s._pending_install = s._pending_resume = s._pending_level6_apply = s._pending_skill = None
    s._availability_rescanner = s._session_memory = s._learning = None
    s._odav = mock.Mock()
    s._odav.execute.return_value = SimpleNamespace(success=True, message="Done.", blocked=False)
    with mock.patch.object(jarvis, "_ledger"), mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        s._conversation_loop(single_command=False)
    return [c.args[0] for c in s._odav.execute.call_args_list], [c.args[0] for c in s._speak.call_args_list]


def _unsure(sure=False):
    return Doubt(["type", "give"], ["sift", "reaction"], ["today", "in", "notepad"], ["cephalexin", "ceftriaxone"], sure)


HEARD = "type give sift reaction today in notepad"


def test_the_chosen_name_is_what_gets_typed():
    done, spoken = _talk(HEARD, _unsure(), "two")
    assert done == ["type give ceftriaxone today in notepad"]
    assert any("Which one did you say?" in t for t in spoken)


@pytest.mark.parametrize("reply", ["", "what", "yes", "no", "none"])
def test_without_a_clear_choice_nothing_is_typed(reply):
    done, spoken = _talk(HEARD, _unsure(), reply)
    assert done == [] and any("I didn't do anything" in t for t in spoken)


def test_no_keeps_an_ordinary_word_the_first_ear_was_sure_of():
    unsure = Doubt(["type", "meeting", "with", "the"], ["principal"], ["in", "notepad"], ["perindopril"], True)
    done, _ = _talk("type meeting with the principal in notepad", unsure, "no")
    assert done == ["type meeting with the principal in notepad"]


def test_a_plain_order_is_never_held_up():
    unsure = Doubt(["close"], ["notepad"], [], ["nepal"])
    done, spoken = _talk("close notepad", unsure)
    assert done == ["close notepad"] and not any("Did you say" in t for t in spoken)
