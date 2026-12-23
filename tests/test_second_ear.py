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
    assert "type give blank today in notepad" in d.question() and "One, cephalexin." in d.question() and "none" in d.question()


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
def _talk(heard, unsure, *replies, single=False):
    import jarvis
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s.state, s._state_lock, s._running = jarvis.JarvisState.LISTEN, threading.Lock(), True
    s._last_activity = jarvis.time.time()
    queue, doubts = [heard, *replies], list(unsure) if isinstance(unsure, (list, tuple)) else [unsure]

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
        s._conversation_loop(single_command=single)
    return [c.args[0] for c in s._odav.execute.call_args_list], [c.args[0] for c in s._speak.call_args_list]


def _unsure(sure=False):
    return Doubt(["type", "give"], ["sift", "reaction"], ["today", "in", "notepad"], ["cephalexin", "ceftriaxone"], sure)


HEARD = "type give sift reaction today in notepad"


def test_the_chosen_name_is_what_gets_typed():
    done, spoken = _talk(HEARD, _unsure(), "two")
    assert done == ["type give ceftriaxone today in notepad"]
    assert any("Which is it?" in t for t in spoken)


@pytest.mark.parametrize("reply", ["", "what", "yes", "no", "none", "cancel"])
def test_without_a_clear_choice_nothing_is_typed(reply):
    done, spoken = _talk(HEARD, _unsure(), reply)
    assert done == [] and any("I didn't do anything" in t for t in spoken)


def test_no_keeps_an_ordinary_word_the_first_ear_was_sure_of():
    unsure = Doubt(["type", "meeting", "with", "the"], ["principal"], ["in", "notepad"], ["perindopril"], True)
    done, _ = _talk("type meeting with the principal in notepad", unsure, "no")
    assert done == ["type meeting with the principal in notepad"]


PRINCIPAL = "type meeting with the principal in notepad"


def _principal():
    return Doubt(["type", "meeting", "with", "the"], ["principal"], ["in", "notepad"], ["perindopril"], True)


@pytest.mark.parametrize("reply", ["cancel", "stop", "never mind", "don't type that", "no i said penicillin", "no wait", ""])
def test_anything_but_a_bare_no_runs_nothing(reply):  # review B1
    done, _ = _talk(PRINCIPAL, _principal(), reply)
    assert PRINCIPAL not in done and not any("perindopril" in d for d in done)


@pytest.mark.parametrize("order", ["close notepad", "what can i press in calculator", "set volume to fifty", "mute", "open calculator", "scroll down"])
def test_a_plain_order_is_never_held_up(order):  # review B2
    words = order.split()
    unsure = Doubt(words[:1], words[1:2] or words[:1], words[2:], ["depressant"])
    _, spoken = _talk(order, unsure)
    assert not any("Did you say" in t or "Which is it" in t for t in spoken)


def test_a_sentence_that_makes_no_sense_either_way_gets_no_question():
    unsure = Doubt(["he", "walked", "to", "the"], ["bathroom"], ["without", "help"], ["bastar"])
    _, spoken = _talk("he walked to the bathroom without help", unsure)
    assert not any("Did you say" in t for t in spoken)


def test_after_none_the_same_question_is_not_asked_again():  # review B2: it used to go round for ever
    done, spoken = _talk(HEARD, [_unsure(), _unsure()], "none", "no", HEARD)
    assert sum("Which is it?" in t for t in spoken) == 1 and done == [HEARD]


@pytest.mark.parametrize("reply,done_as_heard", [("yes", True), ("no", False), ("", False), ("cancel", False), ("yes but later", False)])
def test_after_none_it_asks_whether_it_is_right_as_heard(reply, done_as_heard):
    """Without this, "none" was a dead end for an ordinary word that only looked doubtful."""
    done, spoken = _talk(HEARD, [_unsure()], "none", reply)
    assert any(f"right as I heard it: '{HEARD}'" in t for t in spoken) and done == ([HEARD] if done_as_heard else [])


def test_two_hidden_names_are_two_questions():  # review F3
    first = _pair("type give", "sift reaction", "x", "and")[0]
    t = first[-1].end
    second = _pair("type give", "x", "ceftriaxone", "and")[1]
    first += [*_spread("fuels my duty", t, t + 1.2), *_line("today in notepad", 1.0, t + 1.2)]
    second += [*_spread("furosemide", t, t + 1.2), *_line("today in notepad", 1.0, t + 1.2)]
    d = se.doubt(first, [second], LISTED)
    assert d.options[0] == "ceftriaxone" and len(d.more) == 1
    n = d.then(d.with_word("ceftriaxone"))
    assert n.with_word("furosemide") == "type give ceftriaxone and furosemide today in notepad"
    replies = ["one" if len(d.options) > 1 else "yes", "one" if len(n.options) > 1 else "yes"]
    done, _ = _talk(" ".join(w.text for w in first), d, *replies)
    assert done == ["type give ceftriaxone and furosemide today in notepad"]
    assert _talk(" ".join(w.text for w in first), se.doubt(first, [second], LISTED), replies[0], "cancel")[0] == []


def test_the_question_repeats_the_sentence_so_a_lost_dose_is_noticed():
    d = Doubt(["type", "give"], ["x"], ["today", "in", "notepad"], ["furosemide"])
    assert "type give furosemide today in notepad" in d.question()


def test_one_medicine_with_two_spellings_is_one_choice():
    first, second = _pair("type give", "fuels my duty", "furosemide", "today in notepad")
    assert "frusemide" not in se.doubt(first, [second], LISTED).options


def test_in_one_command_mode_it_can_be_said_again():
    done, _ = _talk(HEARD, _unsure(), "what", "open calculator", single=True)
    assert done == ["open calculator"]


def test_names_with_and_without_a_pronunciation_are_listened_for_apart():
    """Runs 51250371518 and 51253071524: in one listening, the phrases for names the
    model can't pronounce drowned the ones it can."""
    listed = {"ceftriaxone": {"kind": "medicine", "known": 40}, "aceclofenac": {"kind": "medicine", "known": 20, "as": ["a sick love in act", "ceftriaxone", "today"]}}
    assert se.only_by_sound(listed) == {"a sick love in act": ["aceclofenac"]}
    assert se.ways_to_hear(listed) == {"ceftriaxone": ["ceftriaxone"], "aceclofenac": ["aceclofenac"], "a sick love in act": ["aceclofenac"]}


@pytest.mark.parametrize("known,by_sound,want", [
    ([], [(1, 3, ["aceclofenac"], False)], [(1, 3, ["aceclofenac"], False)]),
    ([(1, 3, ["ceftriaxone", "cefixime", "cefazolin"], False)], [(2, 4, ["aceclofenac"], True)], [(1, 3, ["ceftriaxone", "cefixime", "aceclofenac"], False)]),
    ([(1, 3, ["ceftriaxone"], False)], [(1, 3, ["ceftriaxone"], False)], [(1, 3, ["ceftriaxone"], False)]),
    ([(4, 5, ["ceftriaxone"], False)], [(1, 2, ["aceclofenac"], False)], [(1, 2, ["aceclofenac"], False), (4, 5, ["ceftriaxone"], False)]),
    ([], [(5, 6, ["aceclofenac"], False)], []),  # the first ear wrote "metformin" there
])
def test_the_two_listenings_become_one_question(known, by_sound, want):
    first = [Word(w, i, i + 1, 0.9) for i, w in enumerate("give a sick love today metformin".split())]
    assert se._together(known, by_sound, first, {"metformin": {}, "ceftriaxone": {}, "aceclofenac": {}}) == want


@pytest.mark.parametrize("reply,three,two", [("free", "c", None), ("tree", "c", None), ("three", "c", None), ("won", "a", "a"), ("too", "b", "b"), ("feel free", None, None)])
def test_three_is_often_heard_as_free(reply, three, two):
    """As heard in the hearing test 51256327680."""
    assert Doubt([], ["x"], [], ["a", "b", "c"]).answer(reply) == three and Doubt([], ["x"], [], ["a", "b"]).answer(reply) == two


def test_a_name_the_main_ear_wrote_itself_is_offered_first():
    first, second = _pair("type give", "ceftriaxone", "cephalexin", "today in notepad", sure=0.6)
    [(_, _, options, _)] = se._hidden(first, [second], LISTED, se.ways_to_hear(LISTED), whisper=True)
    assert options[0] == "ceftriaxone" and "cephalexin" in options


@pytest.mark.parametrize("said,name,sure,asks", [
    ("raunchy", "ranchi", 0.75, True), ("metaprolol", "metoprolol", 0.7, True), ("gifts of three excellent", "ceftriaxone", 0.3, True),
    ("the weather", "tiruvarur", 0.97, False), ("manager", "mandya", 0.96, False), ("is", "hooghly", 0.99, False), ("lab at", "adilabad", 0.98, False), ("stable", "scabies", 0.96, False),
])
def test_when_whisper_is_doubted(said, name, sure, asks):
    """From the hearing test 51289433267: what it said of names it got wrong, and of ordinary words it got right."""
    kind = LISTED[name]["kind"]
    assert se._worth_asking("".join(said.split()), name, kind, sure, 0.6, True) is asks


# ------------------------------------------------------------ words that don't exist

LIKE = se.SoundsLike(LISTED)
REAL = set("type give refer to for x ray today in notepad open the a and is stable patient check play music on youtube go circle of".split())


def _heard(text, unsure=(), sure=0.95):
    return [Word(w, 0.3 * i, 0.3 * i + 0.3, 0.4 if w in unsure or w not in REAL else sure) for i, w in enumerate(text.split())]


@pytest.mark.parametrize("text,name", [
    ("type refer to jarragram for x ray in notepad", "jhargram"), ("type give bilobin today in notepad", "bilirubin"), ("type give metaprolol today in notepad", "metoprolol"),
    ("type give ondensetron today in notepad", "ondansetron"),
])
def test_a_word_that_does_not_exist_leads_to_the_name_it_sounds_like(text, name):
    found = LIKE.hidden(_heard(text), lambda w: w not in REAL)
    assert name in [n for _, _, options, _ in found for n in options], found


@pytest.mark.parametrize("text", ["type the patient is stable in notepad", "play music on youtube", "type give 500 today in notepad", "type give qzx today in notepad", "type give metoprolol today in notepad"])
def test_ordinary_words_numbers_and_right_names_are_left_alone(text):
    assert LIKE.hidden(_heard(text), lambda w: w not in REAL and w != "metoprolol") == []


def test_likeness_corrects_a_wrong_guess_in_the_same_place():
    found = [(3, 5, ["rifabutin", "rutin", "rifapentine"], False)]
    assert se._add_by_likeness(found, [(4, 5, ["jhargram"], False)]) == [(3, 5, ["jhargram", "rifabutin", "rutin"], False)]
    assert se._add_by_likeness([], [(4, 5, ["jhargram"], False)]) == [(4, 5, ["jhargram"], False)]


def test_a_word_beside_the_name_is_not_lost():
    """Spoken check 51300432139: "refer to jarragram for x ray" became "refer to jhargram x ray"."""
    first = [Word("refer", 0, .3, .95), Word("to", .3, .5, .95), Word("jarragram", .5, 1.0, .4), Word("for", 1.0, 1.2, .7), Word("x", 1.2, 1.4, .9)]
    line = [Word("refer", 0, .3), Word("to", .3, .5), Word("jhargram", .5, 1.15), Word("for", 1.15, 1.25), Word("x", 1.25, 1.4)]
    assert se._trim(first, 2, 4, line[2], line) == (2, 3)
    assert se._trim(first, 1, 4, line[2], line) == (2, 3)
    assert se._trim(first, 2, 4, line[2], line[:3]) == (2, 4)  # the second ear heard no "for": it may belong to the name
    assert se._trim(first, 3, 4, line[2], line) == (3, 4)      # never nothing
