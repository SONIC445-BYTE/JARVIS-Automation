"""The three ears together: a quick one, Whisper for sentences, and answers that need
two listenings. The models themselves are measured in tools/speech_eval."""
import json
import sys
import threading
import types

import numpy as np
import pytest

from WakeService import answers, local_stt, whisper_ear
from WakeService.second_ear import Timed, Word


# ------------------------------------------------------------ answers

@pytest.mark.parametrize("among,free,counts", [
    ("yes", "yes", "yes"), ("yes", "yeah", "yes"), ("go ahead", "go ahead", "go ahead"), ("yes", "chest", ""), ("yes", "guess", ""), ("yes [unk]", "yes but later", ""), ("[unk]", "yes", ""),
    ("no", "know", "no"), ("no", "", "no"), ("cancel", "council", "cancel"), ("three", "free", "three"), ("the second one", "the second one", "the second one"), ("less", "yes", ""), ("", "", ""),
    ("the patient", "the patient is", ""), ("yes no", "yes no", ""),
])
def test_a_yes_needs_two_listenings(among, free, counts):
    assert answers.settle(among, free) == counts


def test_jarvis_takes_every_yes_the_ear_can_hear_and_no_other_answer_as_a_yes():
    import jarvis
    from WakeService.second_ear import Doubt
    one = Doubt([], ["x"], [], ["ceftriaxone"])
    for yes in answers.YES:
        assert jarvis._is_affirmative(yes) or one.answer(yes) == "ceftriaxone", yes
    for other in answers.NO + answers.WHICH:
        assert not jarvis._is_affirmative(other) and one.answer(other) is None, other


def test_yes_from_the_main_ear_alone_does_not_count():
    assert answers.no_yes_from("Yes.") == answers.no_yes_from("go ahead") == "" and answers.no_yes_from("ceftriaxone") == "ceftriaxone" and answers.no_yes_from("no") == "no"


# ------------------------------------------------------------ Whisper's writing and its files

@pytest.mark.parametrize("wrote,means", [
    ("Open Notepad, please.", "open notepad please"), ("Set an alarm for 6:30 p.m.", "set an alarm for 6:30 pm"), ("BP is 120/80, SpO2 98%.", "bp is 120/80 spo2 98 percent"),
    ("Give 2.5 mg. Then review.", "give 2.5 mg then review"), ("He\u2019s stable; follow-up in 2 days!", "he's stable follow up in 2 days"), ("...", ""),
])
def test_it_is_written_as_the_orders_are(wrote, means):
    assert whisper_ear.as_spoken(wrote) == means


def test_orders_written_by_whisper_are_understood():
    from AgentCore.intent_router import IntentRouter
    r = IntentRouter()
    for wrote, skill in (("Set volume to 40%.", "volume_set"), ("Set an alarm for 6:30 a.m.", "alarm"), ("Remind me to call the lab at 5 p.m.", "reminders"), ("Next patient.", "opd_next"),
                         ("Open WhatsApp every day at 9 a.m.", "schedule_add"), ("Switch to auto mode.", "permissions_auto")):
        assert r.classify(whisper_ear.as_spoken(wrote)).extracted_entities.get("skill") == skill, wrote


@pytest.fixture
def known(monkeypatch):
    import hashlib
    body = {"config.json": b"{}", "model.bin": b"the model"}
    monkeypatch.setattr(whisper_ear, "FILES", {n: hashlib.sha256(b).hexdigest() for n, b in body.items()})
    asked = []

    def get(url, to):
        asked.append(url)
        to.write_bytes(body[url.rsplit("/", 1)[1]])
    monkeypatch.setattr(whisper_ear.urllib.request, "urlretrieve", get)
    return body, asked


def test_the_model_is_fetched_once(tmp_path, known):
    home = whisper_ear.fetch(tmp_path)
    assert (home / "model.bin").read_bytes() == b"the model" and len(known[1]) == 2
    whisper_ear.fetch(tmp_path)
    assert len(known[1]) == 2


def test_a_changed_model_is_refused(tmp_path, known):
    known[0]["model.bin"] = b"something else"
    with pytest.raises(OSError, match="isn't the file I know"):
        whisper_ear.fetch(tmp_path)
    assert not (tmp_path / whisper_ear.NAME / "model.bin").exists() and not list(tmp_path.rglob("*.part"))


def test_every_file_of_the_model_is_known_by_its_hash():
    assert all(len(sha) == 64 for sha in whisper_ear.FILES.values()) and len(whisper_ear.REVISION) == 40


def _words(text):
    return [Word(w, i, i + 1, 0.9) for i, w in enumerate(text.split())]


@pytest.mark.parametrize("wrote,means", [
    ("close tab close tab", "close tab"), ("mute mute mute", "mute"), ("type fever in notepad type fever in notepad type fever", "type fever in notepad"), ("open notepad", "open notepad"),
    ("type fever in notepad and type fever in notepad", "type fever in notepad and type fever in notepad"), ("set an alarm for 6 a m", "set an alarm for 6 am"), ("remind me to eat at 5 p m", "remind me to eat at 5 pm"),
    ("set an alarm for 6:30 p m", "set an alarm for 6:30 pm"), ("set an alarm for 6a", "set an alarm for 6 am"), ("give a m tablet", "give a m tablet"), ("open what's up", "open whatsapp"),
    ("send hi to mom on what's up", "send hi to mom on whatsapp"), ("type he said what's up in notepad", "type he said what's up in notepad"), ("", ""),
    ("tape give paracetamol in notepad", "type give paracetamol in notepad"), ("tape the wound", "tape the wound"),
])
def test_small_slips_of_whisper(wrote, means):
    assert " ".join(w.text for w in whisper_ear.tidy(whisper_ear.once(_words(wrote)))) == means


def test_the_end_of_the_speech_is_where_it_gets_quiet():
    loud, quiet = np.full(16000, 0.3, dtype="float32"), np.full(16000, 0.001, dtype="float32")
    assert whisper_ear.spoken_until(np.concatenate([quiet, loud, quiet])) == pytest.approx(2.0)
    assert whisper_ear.spoken_until(np.concatenate([loud, quiet, loud, quiet, quiet])) == pytest.approx(3.0)  # a pause is not the end
    assert whisper_ear.spoken_until(np.concatenate([loud, 0.5 * loud])) == pytest.approx(2.0) and whisper_ear.spoken_until(np.zeros(0)) == 0.0


def test_what_is_written_after_the_last_sound_is_dropped(monkeypatch):
    ear = whisper_ear.WhisperEar.__new__(whisper_ear.WhisperEar)
    ear._one_at_a_time, ear._prompt, ear._beam, ear._fit, ear._margin = threading.Lock(), None, 5, True, 2.0
    said = [types.SimpleNamespace(word=w, start=a, end=b, probability=0.9) for w, a, b in ((" Next", 0.0, 0.5), (" patient.", 0.5, 1.0), (" Thanks", 1.6, 1.8), (" for", 1.8, 1.8), (" watching!", 1.8, 1.9))]
    ear._model = types.SimpleNamespace(transcribe=lambda audio, **k: ([types.SimpleNamespace(words=said)], None))
    sound = np.concatenate([np.full(16000, 9000), np.zeros(16000)]).astype("int16").tobytes()
    assert ear.hear(sound)[0] == "next patient" and ear._model.frames == 500  # five seconds are the least it looks at


# ------------------------------------------------------------ listening

class Quick:
    """The quick ear, following a script: one entry for each half second of sound:
    None (nothing yet), ("...", ) still speaking, or a finished sentence."""

    def __init__(self, script):
        self.script, self.now, self.said = list(script), "", ""

    def Reset(self):
        self.now = ""

    def AcceptWaveform(self, sound):
        step = self.script.pop(0) if self.script else None
        self.now = step[0] if isinstance(step, tuple) else ""
        self.said = step if isinstance(step, str) else ""
        return isinstance(step, str)

    def Result(self):
        return json.dumps({"text": self.said, "result": [{"word": w, "start": i, "end": i + 1, "conf": 1.0} for i, w in enumerate(self.said.split())]})

    def PartialResult(self):
        return json.dumps({"partial": self.now})

    def FinalResult(self):
        self.said = self.now
        return self.Result()


@pytest.fixture
def ears(monkeypatch):
    class Stream:
        loud = 0.5

        def __init__(self, callback, **k):
            self.callback, self.on = callback, True

        def __enter__(self):
            def speak():
                for n in range(400):
                    if not self.on:
                        return
                    loud = Stream.loud if isinstance(Stream.loud, float) else Stream.loud[min(n, len(Stream.loud) - 1)]
                    self.callback(np.full((8000, 1), loud, dtype=np.float32), 8000, None, None)
                    threading.Event().wait(0.002)
            self.t = threading.Thread(target=speak, daemon=True)
            self.t.start()
            return self

        def __exit__(self, *a):
            self.on = False
            self.t.join(2)
    monkeypatch.setitem(sys.modules, "sounddevice", types.SimpleNamespace(InputStream=Stream))
    monkeypatch.setattr(local_stt.LocalSTT, "_initialize", lambda self: None)

    def make(script, whisper=None, among=None, loud=0.5):
        Stream.loud = loud
        s = local_stt.LocalSTT()
        s._recognizer = Quick(script)
        s._first = Timed(s._recognizer)
        s.heard = []
        if whisper is not None:
            def hear(sound):
                s.heard.append(len(sound))
                if isinstance(whisper, Exception):
                    raise whisper
                return whisper, [Word(w, i, i + 1, 0.9) for i, w in enumerate(whisper.split())]
            s._whisper = types.SimpleNamespace(hear=hear)
        if among is not None:
            s._answers = lambda sound, free: answers.settle(among, free)
        return s
    return make


class Second:
    """The second ear: counts the sound since it last started afresh."""

    def __init__(self, fails=False):
        self.asked, self.bytes, self.fails = [], 0, fails

    def begin(self):
        self.bytes = 0

    def accept(self, sound):
        if self.fails:
            raise RuntimeError("no memory")
        self.bytes += len(sound)

    def guesses(self):
        return [self.bytes]

    def compare(self, words, guesses, whisper=False):
        self.asked.append([w.text for w in words])
        return "doubt"

    def doubt(self, words, sound, whisper=False):
        return self.compare(words, [len(sound)])


def test_the_second_ear_starts_afresh_after_noise(ears):
    s = ears(["the", ("open",), "open notepad"], whisper="open notepad")
    s._second = Second()
    assert s.listen_once(5) == "open notepad" and s._second.bytes == 2 * 16000 and s.take_doubt() == "doubt"


def test_a_failing_second_ear_costs_only_the_question(ears):
    s = ears(["open notepad"], whisper="open notepad")
    s._second = Second(fails=True)
    assert s.listen_once(5) == "open notepad" and s.take_doubt() is None


def test_after_a_question_the_second_ear_works_only_if_it_was_no_answer(ears):
    s = ears(["yes"], whisper="yes", among="yes")
    s._second = Second()
    assert s.listen_once(5, answer=True) == "yes" and s._second.asked == []
    s = ears(["ceph try axon"], whisper="ceftriaxone", among="[unk]")
    s._second = Second()
    assert s.listen_once(5, answer=True) == "ceftriaxone" and s._second.asked == [["ceftriaxone"]]


def test_the_sentence_comes_from_whisper_and_the_second_ear_gets_its_words(ears):
    s = ears([("gifts",), "give gifts of three excellent"], whisper="give ceftriaxone")
    s._second = second = Second()
    assert s.listen_once(5) == "give ceftriaxone" and second.asked == [["give", "ceftriaxone"]] and s.take_doubt() == "doubt" and s.take_doubt() is None
    assert second.bytes == 2 * 16000  # it heard the same sound, while it was spoken
    assert s.heard == [2 * 16000]  # both half seconds of it


@pytest.mark.parametrize("script,loud", [([None] * 400, 0.5), (["the"] + [None] * 400, 0.5), (["thank you"] * 400, 0.001)])
def test_whisper_is_never_asked_about_silence(ears, script, loud):
    s = ears(script, whisper="thank you", loud=loud)
    assert not s.listen_once(0.2) and s.heard == []


@pytest.mark.parametrize("whisper", [RuntimeError("no memory"), "", None])
def test_without_whisper_the_quick_ear_does_it(ears, whisper):
    assert ears(["open notepad"], whisper=whisper).listen_once(5) == "open notepad"


@pytest.mark.parametrize("quick,among,whisper,hears", [
    ("yes", "yes", "yes", "yes"), ("chest", "yes", "yes", None), ("chest", "yes", "chest", "chest"), ("yeah", "less", "yes", None), ("know", "no", "phew", "no"), ("free", "three", "free", "three"),
    ("ceph try axon", "[unk]", "ceftriaxone", "ceftriaxone"), ("open notepad", "[unk]", "open notepad", "open notepad"),
])
def test_after_a_question(ears, quick, among, whisper, hears):
    s = ears([quick] + [None] * 400, whisper=whisper, among=among)
    assert (s.listen_once(0.3, answer=True) or None) == hears
    assert not s.heard if answers.settle(among, quick) else s.heard


def test_outside_a_question_an_answer_is_just_a_sentence(ears):
    assert ears(["yes"], whisper="yes", among="yes").listen_once(5) == "yes"


LOUD, QUIET = 0.5, 0.01


def test_whisper_starts_in_the_pause_and_is_not_asked_twice(ears):
    s = ears([("open",), ("open notepad",), ("open notepad",), ("open notepad",), ("open notepad",), "open notepad"], whisper="open notepad", loud=[LOUD, LOUD, QUIET])
    assert s.listen_once(5) == "open notepad" and s.heard == [4 * 16000]  # two loud and two quiet pieces


def test_a_very_slow_pc_gets_the_quick_ears_words(ears, monkeypatch):
    monkeypatch.setattr(local_stt, "PATIENCE", 0.05)
    s = ears(["open notepad"], whisper="open notepad please")
    s._whisper = types.SimpleNamespace(hear=lambda sound: threading.Event().wait(1) or ("too late", []))
    assert s.listen_once(5) == "open notepad"


def test_if_the_person_goes_on_whisper_hears_the_whole_sentence(ears):
    s = ears([("give",), ("give",), ("give",), ("give two",), ("give two",), ("give two",), "give two"], whisper="give two tablets", loud=[LOUD, QUIET, QUIET, LOUD, QUIET])
    assert s.listen_once(5) == "give two tablets" and s.heard == [3 * 16000, 6 * 16000]


def test_in_a_noisy_room_it_waits_for_the_quick_ear(ears):
    s = ears([("open",)] * 6 + ["open notepad"], whisper="open notepad", loud=[LOUD, 0.3])
    assert s.listen_once(5) == "open notepad" and s.heard == [7 * 16000]


def test_a_problem_in_the_pause_costs_only_whisper(ears):
    s = ears([("open notepad",)] * 5 + ["open notepad"], whisper=RuntimeError("no memory"), loud=[LOUD, QUIET])
    assert s.listen_once(5) == "open notepad"


@pytest.mark.parametrize("said", ["yes", "number two", "no thanks"])
def test_an_answer_is_taken_at_once(ears, said):
    s = ears([(said,)] * 400, whisper="", among=said, loud=[LOUD, QUIET])
    assert s.listen_once(5, answer=True) == said and len(s._recognizer.script) > 390  # after three quiet pieces


def test_half_an_answer_is_not_taken_early(ears, monkeypatch):
    monkeypatch.setattr(local_stt, "LONGEST", 0.3)
    s = ears([("yes but",)] * 400, whisper="yes but later", among="", loud=[LOUD, QUIET])
    assert s.listen_once(0.2, answer=True) == "yes but later" and len(s._recognizer.script) < 390


def test_a_long_sentence_is_not_cut_when_the_waiting_time_is_over(ears):
    s = ears([("give",)] * 120 + ["give paracetamol for five days"], whisper="give paracetamol for five days")
    assert s.listen_once(0.05) == "give paracetamol for five days"


def test_noise_before_a_sentence_is_not_part_of_it(ears):
    s = ears(["the", ("open",), "open notepad"], whisper="open notepad")
    assert s.listen_once(5) == "open notepad" and s.heard == [2 * 16000]


def test_the_ear_before_can_be_brought_back(monkeypatch, tmp_path):
    loaded = []
    monkeypatch.setattr(local_stt.LocalSTT, "MODEL_DIR", tmp_path)
    monkeypatch.setattr(local_stt.LocalSTT, "_download_model", lambda self, name="", url="", size="": loaded.append(name))
    for ear, model in (("vosk", "vosk-model-en-us-0.22"), ("whisper", "vosk-model-en-us-0.22-lgraph"), ("", "vosk-model-en-us-0.22-lgraph")):
        monkeypatch.setenv("JARVIS_EAR", ear)
        monkeypatch.setitem(sys.modules, "vosk", types.SimpleNamespace(Model=None, KaldiRecognizer=None))
        local_stt.LocalSTT()
        assert loaded.pop() == model
