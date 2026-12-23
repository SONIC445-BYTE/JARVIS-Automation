"""Hypo and hyper: one small sound, the opposite illness. JARVIS asks before it writes one down."""
import pytest

from tests.test_agent_supervised import _talk
from WakeService import high_low
from WakeService import whisper_ear as we
from WakeService.second_ear import Word

NOTE = "type known hypertension on treatment in notepad"


@pytest.mark.parametrize("text,words", [
    ("known hypertension", ["hypertension, high blood pressure"]), ("hypo tension and hyper-kalaemia", ["hypotension, low blood pressure", "hyperkalaemia, high potassium"]),
    ("Hypoechoic lesion", ["hypoechoic, darker on the scan"]), ("hyperthyroid", ["hyperthyroid, high thyroid"]), ("hypodense areas, hyperplasia", ["hypodense, darker on the scan", "hyperplasia, too much grown"]),
    ("hypochondriac pain, hyperactive bowel sounds, hypothesis, hypodermic, the patient is hyper", []), ("no fever", []), ("", []),
])
def test_which_words(text, words):
    assert [f"{f.word}, {f.meaning}" for f in high_low.find(text)] == words


def test_the_other_word_and_back():
    f = high_low.find("known hypertensives")[0]
    assert f.word == "hypertensives" and f.other.word == "hypotensives" and f.other.other.word == f.word
    assert high_low.with_word("known hyper tension on treatment", high_low.find("known hyper tension on treatment")[0], "hypotension") == "known hypotension on treatment"


def test_asked_before_it_is_written():
    n, _, spoken = _talk(NOTE, "yes")
    assert spoken[0] == "Let me check one word: hypertension, high blood pressure? Say yes or no." and "known hypertension on treatment" in str(n.calls)


def test_the_other_one_after_a_no():
    n, _, spoken = _talk(NOTE, "no", "yes")
    assert spoken[1] == "Then is it hypotension, low blood pressure? Say yes or no." and "known hypotension on treatment" in str(n.calls)


@pytest.mark.parametrize("answers", [["no", "no"], ["what"], ["no", "perhaps"], [""]])
def test_without_a_clear_answer_nothing_is_written(answers):
    n, _, spoken = _talk(NOTE, *answers)
    assert n.calls == [] and "I didn't do anything" in " ".join(spoken)


def test_each_word_once():
    n, _, spoken = _talk("type hypokalemia corrected but hypertension persists and hypokalemia may return in notepad", "yes", "no", "yes")
    assert [s.split(", ")[0] for s in spoken[:3]] == ["Let me check one word: hypokalemia", "Let me check one word: hypertension", "Then is it hypotension"]
    assert "hypokalemia corrected but hypotension persists and hypokalemia may return" in str(n.calls)


def test_not_in_a_plain_order_or_a_question():
    for said in ("open notepad", "what is hypertension"):
        _, _, spoken = _talk(said)
        assert not any("check one word" in s for s in spoken)


def test_a_note_for_a_patient_is_asked_about_too():
    _, _, spoken = _talk("note for this patient hypotension since morning", "no", "no")
    assert "hypotension, low blood pressure?" in spoken[0]


def test_a_word_the_person_just_chose_is_not_asked_again():
    from tests.test_followup import _talk_with_ears
    from WakeService.second_ear import Doubt
    said = "type hypoviroid since last year in notepad"
    doubt = Doubt(["type"], ["hypoviroid"], "since last year in notepad".split(), ["hypothyroid"], False)
    n, _, spoken = _talk_with_ears((said, doubt, said), "yes")
    assert "hypothyroid since last year" in str(n.calls) and not any("check one word" in t for t in spoken)
    n, _, spoken = _talk("type hypothyroid since last year in notepad", "yes")  # but in the next sentence it is
    assert "Let me check one word: hypothyroid, low thyroid?" in spoken[0]


def _w(text):
    return [Word(t, i, i + 1, 0.9) for i, t in enumerate(text.split())]


def test_a_sentence_written_three_times_over():
    said = "type do not start insulin today"
    got = we.once(_w(f"{said} {said} {said} thank you for watching"), said.split())
    assert " ".join(w.text for w in got) == said
    twice = "type one tablet at night type one tablet at night"  # said twice, and heard twice by both
    assert " ".join(w.text for w in we.once(_w(twice + " please"), twice.split())) == twice + " please"


def test_a_breath_before_the_first_word():
    assert " ".join(w.text for w in we.tidy(_w("1 type the patient is stable"), "type the patient is stable".split())) == "type the patient is stable"
    assert we.tidy(_w("1 type of rash"), "one type of rash".split())[0].text == "1"
