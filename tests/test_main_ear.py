"""The three ears together: a quick one, Whisper for sentences, and answers that need
two listenings. The models themselves are measured in tools/speech_eval."""
import json
import re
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
    ("Give 2.5 mg. Then review.", "give 2.5 mg then review"), ("5,000 units", "5000 units"), ("Rs 1,00,000", "rs 100000"), ("5-7 days", "5 to 7 days"), ("2.5\u20135 mg", "2.5 to 5 mg"), ("Power -2.5.", "power minus 2.5"),
    ("Tablet 1-0-1 after food", "tablet 1 0 1 after food"), (".5 mg", "0.5 mg"), ("500mg", "500 mg"), ("urea96, vitamin b12", "urea 96 vitamin b12"), ("Blood group O-", "blood group o negative"), ("AB+ blood", "ab positive blood"), ("blood is O+.", "blood is o positive"), ("Plan A- review", "plan a review"), ("group B + today", "group b positive today"), ("SpO2 \u2265 94%", "spo2 at least 94 percent"), ("10 mg/kg/day", "10 mg per kg per day"), ("60 mg/dL", "60 mg per dl"), ("BP > 140/90", "bp greater than 140/90"), ("at 5p.m.", "at 5 pm"), ("at 630 a.m.", "at 6:30 am"), ("at 6.30 pm", "at 6:30 pm"), ("at 12 pm", "at 12 pm"), ("give 630 mg", "give 630 mg"), ("take - 2 tablets", "take 2 tablets"), ("He\u2019s stable; follow-up in 2 days!", "he's stable follow up in 2 days"), ("...", ""),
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
    ("set an alarm for 6:30 p m", "set an alarm for 6:30 pm"), ("set an alarm for 6a", "set an alarm for 6 am"), ("ckd stage 3a", "ckd stage 3a"), ("open bed 6a", "open bed 6a"), ("give a m tablet", "give a m tablet"), ("open what's up", "open whatsapp"),
    ("send hi to mom on what's up", "send hi to mom on whatsapp"), ("type he said what's up in notepad", "type he said what's up in notepad"), ("", ""),
    ("calculate 2.5 times 4 calculate 2.5 times 4 calculate 2", "calculate 2.5 times 4"), ("give 25 and 2", "give 25 and 2"),
    ("tape give paracetamol in notepad", "type give paracetamol in notepad"), ("tape the wound", "tape the wound"), ("the word round starts at 9", "the ward round starts at 9"), ("open word", "open word"),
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
    assert ear.hear(sound, until=1.7)[0] == "next patient thanks for watching"  # the quick ear heard words there: they are kept


def _pieces(*cut):
    return [types.SimpleNamespace(word=w, start=float(i), end=i + 1.0, probability=0.9 - i / 100) for i, w in enumerate(cut)]


@pytest.mark.parametrize("cut,means", [
    ((" Give", " digoxin", " 0", ".25", " milligrams"), "give digoxin 0.25 milligrams"), ((" Calculate", " 2", ".5", " times", " 4."), "calculate 2.5 times 4"), ((" BP", " 120", "/80", "."), "bp 120/80"),
    ((" 5", ",000", " units"), "5000 units"), ((" for", " 5", "-7", " days"), "for 5 to 7 days"), ((" power", " -", "2", ".5"), "power minus 2.5"), ((" at", " 5", " p", ".m", "."), "at 5 pm"), ((" stage", " 3a"), "stage 3a"),
    ((" at", " 6", ":30", " a", ".m."), "at 6:30 am"), ((" Open", " Notepad", ",", " please."), "open notepad please"),
])
def test_a_number_that_the_library_cuts_is_put_together(cut, means):
    """Review B1: "2.5" came as " 2" and ".5" and lost its point."""
    words = whisper_ear.tidy(whisper_ear.whole_words(_pieces(*cut)))
    assert " ".join(w.text for w in words) == means and all(a.start <= b.start for a, b in zip(words, words[1:]))


def test_a_dose_reaches_the_order_as_it_was_said():
    from AgentCore.command_router import CommandRouter
    assert CommandRouter().resolve("type give enalapril 2.5 milligrams in notepad").message == "give enalapril 2.5 milligrams"
    assert CommandRouter().resolve("calculate 2.5 times 4").message == "2.5 times 4"


def test_dropped_work_is_never_begun():
    """Review F3: Whisper finished every thrown-away sentence, so the last one waited."""
    ear = whisper_ear.WhisperEar.__new__(whisper_ear.WhisperEar)
    ear._one_at_a_time, did = threading.Lock(), []
    ear._listen = lambda sound: did.append(sound) or []
    assert ear.listen(b"a", wanted=lambda: False) == [] and did == [] and ear.listen(b"b", wanted=lambda: True) == [] and did == [b"b"]


def test_a_damaged_model_is_checked_again(tmp_path, known, monkeypatch):
    home = whisper_ear.fetch(tmp_path)
    (home / "config.json").unlink()  # a file that vanished is fetched again
    whisper_ear.fetch(tmp_path)
    assert (home / "config.json").exists() and len(known[1]) == 3

    class Broken:
        def __init__(self, *a, **k):
            raise RuntimeError("model.bin is broken")
    monkeypatch.setitem(sys.modules, "faster_whisper", types.SimpleNamespace(WhisperModel=Broken))
    with pytest.raises(RuntimeError):
        whisper_ear.WhisperEar(tmp_path)
    assert not (home / "complete.json").exists()  # so every hash is looked at next time


# ------------------------------------------------------------ listening

class Quick:
    """The quick ear, following a script: one entry for each half second of sound:
    None (nothing yet), ("...", ) still speaking, or a finished sentence. Like Vosk it
    says when each word ended, and its clock runs on from sentence to sentence."""

    def __init__(self, script):
        self.script, self.now, self.said, self.clock, self.ends = list(script), "", "", 0.0, []

    def Reset(self):
        self.now, self.ends = "", []

    def AcceptWaveform(self, sound):
        self.clock += len(sound) / 32000
        step = self.script.pop(0) if self.script else None
        self.now = step[0] if isinstance(step, tuple) else ""
        self.said = step if isinstance(step, str) else ""
        self.ends += [self.clock] * (len((self.now or self.said).split()) - len(self.ends))
        return isinstance(step, str)

    def times(self, text):
        return [{"word": w, "start": end - 0.4, "end": end, "conf": 1.0} for w, end in zip(text.split(), self.ends)]

    def Result(self):
        return json.dumps({"text": self.said, "result": self.times(self.said)})

    def PartialResult(self):
        return json.dumps({"partial": self.now, "partial_result": self.times(self.now)})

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
            def listen(sound, wanted=lambda: True):
                s.heard.append(len(sound))
                if isinstance(whisper, Exception):
                    raise whisper
                if callable(whisper):
                    return whisper(sound)
                n, long = len(whisper.split()), len(sound) / 32000
                return [Word(w, i * long / n, (i + 1) * long / n, 0.9) for i, w in enumerate(whisper.split())]
            s._whisper = types.SimpleNamespace(listen=listen)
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
    s._whisper = types.SimpleNamespace(listen=lambda sound, wanted: threading.Event().wait(1) or [Word("late", 0, 1, 0.9)])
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
    s = ears([("yes but",)] * 400, whisper=lambda sound: [Word("yes", 0, 0.2, 0.9), Word("but", 0.2, 0.4, 0.9), Word("later", 0.4, 0.7, 0.9)], among="", loud=[LOUD, QUIET])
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


# ------------------------------------------------------------ the review of 61bab84d

SAID = "note for this patient stop aspirin today and give clopidogrel 75 mg once daily after food".split()


def _whispers_all(sound):
    """A Whisper that hears every word perfectly: five words a second and a half."""
    return [Word(w, i * 0.4, i * 0.4 + 0.4, 0.95) for i, w in enumerate(SAID) if i * 0.4 + 0.4 <= len(sound) / 32000 + 0.01]


def _spoken(quiet_after=6):
    """The quick ear writes a word every 0.4 s: here five words in four half seconds."""
    steps = [(" ".join(SAID[:round((n + 1) * 1.25)]),) for n in range(13)]
    return steps + [steps[-1]] * quiet_after + [" ".join(SAID)]


@pytest.mark.parametrize("what,loud", [
    ("a door slams at the start", [1.0] + [0.15] * 12 + [0.001]), ("a door slams in the middle", [0.15] * 6 + [1.0] + [0.15] * 6 + [0.001]),
    ("a soft ending", [0.5] * 7 + [0.08] * 6 + [0.001]), ("a pause, then softer", [0.5] * 5 + [0.001] * 2 + [0.08] * 6 + [0.001]), ("nothing special", [0.3] * 13 + [0.001]),
])
def test_no_word_is_lost_to_noise_or_a_soft_voice(ears, what, loud):
    """Review B2: loudness alone decided where the sentence ended."""
    s = ears(_spoken(), whisper=_whispers_all, loud=loud)
    assert s.listen_once(5) == " ".join(SAID), what


def test_what_whisper_invents_in_the_silence_is_still_dropped(ears):
    def invents(sound):
        return [Word("next", 0.0, 0.5, 0.9), Word("patient", 0.5, 1.0, 0.9)] + [Word(w, 2.4, 2.6, 0.4) for w in ("thanks", "for", "watching")]
    s = ears([("next",), ("next patient",)] + [("next patient",)] * 4 + ["next patient"], whisper=invents, loud=[LOUD, LOUD, QUIET])
    assert s.listen_once(5) == "next patient"


def test_the_second_ear_is_on_duty_after_every_silent_wait(ears):
    """Review B3: after a silent wait it was still finishing, so the next sentence had no check."""
    class Slow(Second):
        def guesses(self):
            threading.Event().wait(0.05)
            return super().guesses()
    s = ears([], whisper="give ceftriaxone")
    s._second = Slow()
    for _ in range(8):
        s._recognizer.script = [None] * 400
        assert not s.listen_once(0.05)
        s._recognizer.script = [("gifts",), "give gifts of three excellent"]
        assert s.listen_once(5) == "give ceftriaxone" and s.take_doubt() == "doubt" and s._second.bytes == 2 * 16000


def test_two_never_use_the_second_ear_at_once(ears):
    """Review F2: Vosk isn't made for that."""
    class Busy(Second):
        inside = worst = 0

        def _in(self, wait=0.0):
            Busy.inside += 1
            Busy.worst = max(Busy.worst, Busy.inside)
            threading.Event().wait(wait)
            Busy.inside -= 1

        def accept(self, sound):
            self._in(0.002)

        def guesses(self):
            self._in(0.3)
            return [0]

        def doubt(self, words, sound, whisper=False):
            self._in(0.05)
            return "doubt"
    s = ears(["give ceftriaxone"], whisper="give ceftriaxone")
    s._second = Busy()
    slow, local_stt._Alongside.guesses = local_stt._Alongside.guesses, lambda self: None  # as if the five seconds were over
    try:
        s.listen_once(5)
        s._recognizer.script = ["ceph try axon"]
        s.listen_once(5, answer=True)
    finally:
        local_stt._Alongside.guesses = slow
    assert Busy.worst == 1 and s.take_doubt() == "doubt"


_WAYS = [f"{a}{b}{c}" for a in ("", "jarvis ", "please ") for b in sorted(answers.WHOLE_YES | answers.RIGHT_NAME | set(answers.YES)) for c in ("", " please", " thanks", ".", ", jarvis")]


def test_no_form_of_yes_counts_from_whisper_alone(ears):
    """Review B4: "okay thanks" and "sure go ahead" got through."""
    import jarvis
    from WakeService.second_ear import Doubt
    one = Doubt([], ["x"], [], ["ceftriaxone"])
    taken = [w for w in _WAYS if jarvis._is_affirmative(w) or one.answer(w)]
    assert len(taken) > 450 and [w for w in taken if answers.no_yes_from(w)] == []
    for quick, among, whisper in (("the chest", "", "okay thanks"), ("guess", "yes", "yeah thanks"), ("a door", "", "sure go ahead"), ("", "", "it's right")):
        assert not ears([quick] + [None] * 400, whisper=whisper, among=among).listen_once(0.3, answer=True), whisper


@pytest.mark.parametrize("both", ["sure go ahead", "okay do it", "yes confirm"])
def test_a_longer_yes_heard_twice_counts(ears, both):
    assert ears([both], whisper="", among=both).listen_once(5, answer=True) == both


def test_continue_after_a_sign_in_page_is_an_answer_too():
    """Review F4: one ear was enough to run the order again."""
    import inspect

    import jarvis
    loop = inspect.getsource(jarvis.PersistentWakeService._conversation_loop)
    assert re.search(r'if self\._question_pending\(\):[^#]*?self\._hear_answer\(', loop)
    assert re.search(r'listen_once\(timeout=8\.0, answer=getattr\(self, "_pending_resume"', loop)
    assert "answer=True" in inspect.getsource(jarvis.PersistentWakeService._hear_answer)


def test_the_person_is_told_once_when_only_the_small_ear_works(ears):
    """Review F6."""
    s = ears([])
    assert s.trouble() == ""  # it may still be loading
    s._main_ear = "missing"
    assert "medicine names" in s.trouble() and s.trouble() == ""
    s = ears(["open notepad"] * 3, whisper=RuntimeError("no memory"))
    s._main_ear = "ready"
    for _ in range(3):
        assert s.trouble() == "" and s.listen_once(5) == "open notepad"
    assert "isn't working" in s.trouble()
    s = ears([])
    s._begun -= 120
    assert "still loading" in s.trouble()


def test_a_sentence_said_while_the_second_ear_was_loading_is_checked_too(ears):
    s = ears([("give",)] * 3 + ["give gifts"], whisper="give gifts")
    real, second = s._first.accept, Second()

    def accept(sound):
        s._second = second
        return real(sound)
    s._first.accept = accept
    assert s.listen_once(5) == "give gifts" and s.take_doubt() == "doubt"


def test_a_word_vosk_writes_late_does_not_throw_the_work_away(ears):
    """Its last word appears up to a second after it was said, when Whisper is already at work."""
    class Late(Quick):
        def Result(self):
            words = [{"word": w, "start": i * 0.5, "end": i * 0.5 + 0.4, "conf": 1.0} for i, w in enumerate(self.said.split())]
            return json.dumps({"text": self.said, "result": words})
    s = ears([], whisper="open notepad", loud=[LOUD, LOUD, QUIET])
    s._recognizer = Late([("open",), ("open",), ("open",), ("open",), ("open notepad",), ("open notepad",), "open notepad"])
    s._first = Timed(s._recognizer)
    monkey, local_stt.LAG = local_stt.LAG, 0.6  # the pieces here are half a second long
    try:
        assert s.listen_once(5) == "open notepad" and s.heard == [4 * 16000]
    finally:
        local_stt.LAG = monkey


def test_the_quick_ear_is_not_asked_for_the_times_of_unfinished_words():
    """Then Vosk holds back the last word, and an answer took 1.8 s instead of 0.8 (run 51308596994)."""
    import inspect
    assert "SetPartialWords(" not in inspect.getsource(local_stt)


@pytest.mark.parametrize("words,a,b,options,left", [
    ("refer to jarragram for x ray", 2, 4, ["jhargram", "jangipur"], "jarragram"), ("give mxs cylinder and metronidazole", 1, 4, ["amoxycillin", "ampicillin"], "mxs cylinder"),
    ("give in de mythason today", 1, 4, ["indomethacin"], "in de mythason"), ("give metal prednisolone and rest", 1, 3, ["methylprednisolone"], "metal prednisolone"), ("refer to bishnup for tests", 2, 4, ["bishnupur"], "bishnup for"),
    ("give sephirox on today", 1, 3, ["cefuroxime"], "sephirox on"), ("give ceftriax and today", 1, 3, ["ceftriaxone"], "ceftriax and"), ("give a zithromycin", 1, 3, ["azithromycin"], "a zithromycin"),
    ("give album in today", 1, 3, ["albumin"], "album in"), ("urea 96 and create a 97.1 today", 3, 6, ["creatinine"], "create a"), ("and create a 9 1.4 today", 1, 4, ["creatinine"], "create a 9"), ("give on them zetron", 1, 4, ["estrone", "ondansetron"], "on them zetron"), ("give for formin now", 1, 3, ["metformin"], "formin"), ("to", 0, 1, ["tobramycin"], "to"),
])
def test_a_little_word_beside_a_name_is_kept_unless_it_is_the_name(words, a, b, options, left):
    """"give for metformin now" is the price: a word too many is heard in the question and
    seen in the note, a lost one is not. The examples are from the hearing test."""
    from WakeService.second_ear import _edges
    line = _words(words)
    x, y = _edges(line, a, b, options)
    assert " ".join(w.text for w in line[x:y]) == left


# ------------------------------------------------------------ numbers need two ears

@pytest.mark.parametrize("text,digits", [
    ("one twenty over eighty", ["120", "80"]), ("bp 120/80", ["120", "80"]), ("three point one and sodium one thirty two", ["3.1", "132"]), ("one hundred and thirty two", ["132"]), ("five thousand units", ["5000"]), ("5 thousand", ["5000"]),
    ("six thirty am", ["630"]), ("at 6:30 am", ["630"]), ("zero point two five", ["0.25"]), ("point five", ["0.5"]), ("one lakh twenty thousand", ["120000"]), ("one oh one", ["101"]), ("nineteen ninety eight", ["1998"]), ("vitamin b12", ["12"]),
    ("five to seven days", ["5", "7"]), ("the patient is stable", []), ("point to it", []), ("", []),
])
def test_the_digits_of_a_sentence(text, digits):
    from WakeService.digits import runs
    assert [d for _, _, d in runs(text.split())] == digits


@pytest.mark.parametrize("main,quick,same,other", [
    ("give 0.25 mg", "give zero point two five milligrams", True, ""), ("give 2 tablets", "give to tablets", True, ""), ("sodium 132", "sodium one thirty to", True, ""), ("temperature 101.4", "temperature one hundred and one point for", True, ""),
    ("total count 11500", "total count eleven thousand five hundred", True, ""), ("platelets 1 lakh 20000", "platelets one lakh twenty thousand", True, ""), ("platelets 150000", "platelets one point five lakh", True, ""),
    ("give 22 mg", "give twenty to mg", True, ""), ("give 20 mg", "give twenty to mg", False, "give 22 mg"), ("give 2 mg", "give to milligrams", True, ""), ("give to mg", "give two milligrams", True, ""), ("give to mg", "give three milligrams", False, "give 3 mg"),
    ("at 12 noon", "at noon", True, ""), ("2nd day of fever", "second day of fever", True, ""), ("2nd day of fever", "third day of fever", False, "3 day of fever"), ("on the 21st", "on the twenty first", True, ""), ("first dose given", "first dose given", True, ""),
    ("bp 130/90", "blood pressure one thirty over ninety", True, ""), ("go to the ward for rest", "go to the ward for rest", True, ""), ("give 5 to 7 days", "give five to seven days", True, ""),
    ("potassium 3.21 today", "potassium three point one today", False, "potassium 3.1 today"), ("sodium 1.32", "sodium one thirty two", False, "sodium 132"), ("bp 120/80", "b p one twenty over eighteen", False, ""),
    # review of 30d8b797: "to" and "for" in front of a number are words
    ("increase insulin 25 units", "increase insulin to five units", False, "increase insulin 5 units"), ("reduce prednisolone 210 mg", "reduce prednisolone to ten milligrams", False, "reduce prednisolone 10 mg"),
    ("give 2 tablets 45 days", "give two tablets for five days", False, "give 2 tablets 5 days"), ("give to tablets for 5 days", "give two tablets for five days", False, "give two tablets for 5 days"),
    # and a number only one ear heard
    ("give aspirin once daily", "give aspirin seventy five milligrams once daily", False, ""), ("give 25 mg", "give the mg", False, ""),
    ("na 141 k 4.2 urea 96 creatinine 4.1", "na one forty one k four point two urea ninety six creatinine one point four", False, "na 141 k 4.2 urea 96 creatinine 1.4"), ("na 141 k 4.2", "na one forty k four point one", False, ""),
])
def test_do_the_ears_agree_about_the_numbers(main, quick, same, other):
    from WakeService.digits import agree, other_way
    assert agree(main.split(), quick.split()) is same
    assert same or other_way(main.split(), quick.split()) == other


def _person(*replies):
    import jarvis
    from AgentCore.intent_router import IntentRouter
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s.said, s.replies = [], list(replies)
    s._router, s._set_state, s._speak = IntentRouter(), lambda state: None, s.said.append
    s._stt = types.SimpleNamespace(listen_once=lambda timeout=0, answer=False: s.replies.pop(0))
    return s


@pytest.fixture
def quiet_ledger(monkeypatch):
    import jarvis
    monkeypatch.setattr(jarvis, "_ledger", lambda *a, **k: None)


def test_a_number_the_ears_disagree_about_is_asked_and_never_swapped_in(ears, quiet_ledger):
    """Hearing test 51310122542: 3.1 was written 3.21, with no question."""
    s = ears(["type potassium three point one today in notepad"], whisper="type potassium 3.21 today in notepad")
    text = s.listen_once(5)
    quick = s.take_numbers()
    assert text == "type potassium 3.21 today in notepad" and quick == "type potassium three point one today in notepad".split() and s.take_numbers() is None
    p = _person("no", "yes")
    assert p._settle_numbers(text, quick) == "type potassium 3.1 today in notepad"
    assert p.said == ["Let me check the numbers. Did you say: type potassium 3.21 today in notepad? Say yes or no.", "Let me check the numbers. Did you say: type potassium 3.1 today in notepad? Say yes or no."]
    assert _person("yes")._settle_numbers(text, quick) == text
    for replies in (["two"], [""], ["maybe"], ["cancel"], ["no", "no"], ["no", ""]):
        p = _person(*replies)
        assert p._settle_numbers(text, quick) is None and "type the numbers yourself" in p.said[-1] and p.replies == []


def test_one_question_covers_every_number_of_the_sentence(quiet_ledger):
    """Review of 30d8b797: only three doubts were kept, so the fourth number passed."""
    p = _person("no")
    assert p._settle_numbers("type sodium 141 potassium 4.2 urea 96 creatinine 4.1 in notepad", "type sodium one forty potassium four point one urea ninety creatinine one point four in notepad".split()) is None
    assert len(p.said) == 2 and "creatinine 4.1" in p.said[0]


@pytest.mark.parametrize("text,quick", [("set volume to 40", "set volume to fourteen"), ("open notepad", "open notepad one")])
def test_a_plain_order_with_a_number_is_not_questioned(quiet_ledger, text, quick):
    p = _person()
    assert p._settle_numbers(text, quick.split()) == text and p.said == []


def test_a_name_is_settled_first_and_the_numbers_of_the_final_sentence_are_checked(quiet_ledger):
    """"create a 9 1.4": the 9 is the end of creatinine, and 1.4 is what both ears heard."""
    from WakeService.second_ear import Doubt
    d = Doubt("type urea 38 and".split(), "create a 9".split(), "1.4 in notepad".split(), ["creatinine", "kharia"])
    p, quick = _person("one"), "type urea thirty eight and creatinine one point four in notepad".split()
    text = p._settle_names("type urea 38 and create a 9 1.4 in notepad", d)
    assert p._settle_numbers(text, quick) == "type urea 38 and creatinine 1.4 in notepad" and len(p.said) == 1
    p = _person("one", "yes")
    text = p._settle_names("type urea 38 and create a 9 14 in notepad", Doubt(d.before, d.said, "14 in notepad".split(), d.options))
    assert p._settle_numbers(text, quick).startswith("type urea 38") and "Let me check the numbers" in p.said[1]


def test_too_many_unsure_names_are_not_half_asked(quiet_ledger):
    from WakeService.second_ear import _question
    line = _words("type give aaa bbb ccc ddd in notepad")
    d = _question(line, [(i, i + 1, ["ceftriaxone", "cefixime"], False) for i in (2, 3, 4, 5)])
    p = _person()
    assert d.too_many == 4 and p._settle_names("type give aaa bbb ccc ddd in notepad", d) is None and "not sure of 4 words" in p.said[0]
    assert _question(line, [(2, 3, ["ceftriaxone"], False)]).too_many == 0


# ------------------------------------------------------------ a slip is put right only if the quick ear agrees

@pytest.mark.parametrize("main,quick,means", [
    ("note for the station temperature 38.5", "note for this patient temperature thirty eight point five", "note for this patient temperature 38.5"),
    ("note for the space in temperature 38.5", "note for this patient temperature thirty eight point five", "note for this patient temperature 38.5"),
    ("note for the station refill the crash cart", "note for the station refill the crash cart", "note for the station refill the crash cart"),
    ("note for these patients clinic is closed on friday", "note for these patients clinic is closed on friday", "note for these patients clinic is closed on friday"),
    ("type haemoglobin 8.4 and notepad", "type haemoglobin eight point four in know that", "type haemoglobin 8.4 in notepad"), ("type we use word and notepad", "type we use word and notepad", "type we use word and notepad"),
    ("calculate 10 divided by 2.5 calculate", "calculate ten divided by two point five", "calculate 10 divided by 2.5"), ("type fever in notepad type", "type fever in notepad", "type fever in notepad"),
    ("note for this patient see yesterday's discharge note", "note for this patient see yesterday's discharge note", "note for this patient see yesterday's discharge note"),
    ("open notepad and type leave the wound open", "open notepad and type leave the wound open", "open notepad and type leave the wound open"),
    ("note for this patient family wants a copy of the note", "", "note for this patient family wants a copy of the note"),
])
def test_a_slip_is_put_right_only_if_the_quick_ear_heard_so(main, quick, means):
    """Review of 30d8b797: a note for the station landed in a patient's record, and the
    last word of "leave the wound open" was lost."""
    loud = (np.ones(16000 * 20, dtype="int16") * 5000).tobytes()
    assert whisper_ear.sentence(_words(main), loud, float(len(quick.split())) and min(len(main.split()), len(means.split())) + 0.0, quick.split())[0] == means


def test_a_last_word_the_quick_ear_misheard_is_not_dropped():
    """Review of 35abaf5d, F1: it wrote "over" for "open", and "open" was lost."""
    loud = (np.ones(16000 * 20, dtype="int16") * 5000).tobytes()
    line = _words("open notepad and type leave the wound open")
    assert whisper_ear.sentence(line, loud, line[-1].end, "open notepad and type leave the wound over".split())[0] == "open notepad and type leave the wound open"


def test_it_stops_listening_when_nothing_new_is_said_for_five_seconds(ears):
    """Once Vosk never noticed the end, and JARVIS listened for 25 seconds."""
    s = ears([("open notepad",)] * 400, whisper="open notepad", loud=[LOUD, LOUD, QUIET])
    assert s.listen_once(5) == "open notepad" and len(s._recognizer.script) > 380
    s = ears([("open notepad",)] * 400, whisper="open notepad", loud=[LOUD, 0.3])  # and in a noisy room
    assert s.listen_once(5) == "open notepad" and len(s._recognizer.script) > 365


def test_no_module_of_the_ears_hides_one_of_pythons_own():
    """The hearing test puts this folder first; a numbers.py there broke numpy."""
    import pathlib
    names = {p.stem for p in pathlib.Path(local_stt.__file__).parent.glob("*.py")}
    assert not names & set(sys.stdlib_module_names)


@pytest.mark.parametrize("main,quick,means", [
    ("set an alarm for 630m", "set an alarm for six thirty am", "set an alarm for 6:30 am"), ("set an alarm for 6 30 m", "set an alarm for six thirty am", "set an alarm for 6 30 am"), ("set an alarm for 6.30 n", "set an alarm for six thirty p m", "set an alarm for 6:30 pm"),
    ("remind me to call the lab at 5", "remind me to call the lab at five pm", "remind me to call the lab at 5 pm"), ("remind me at 5 pm", "remind me at five pm", "remind me at 5 pm"), ("give 25 mg", "give twenty five m", "give 25 mg"), ("type potassium 3.21", "type potassium three point two one am", "type potassium 3.21"), ("give paracetamol 5", "give paracetamol five am", "give paracetamol 5"),
    ("set an alarm for 6030m", "set an alarm for six thirty am", "set an alarm for 6030m"), ("type 14", "type fourteen am", "type 14"), ("open notepad", "open notepad", "open notepad"), ("630m", "", "630m"),
])
def test_am_and_pm_come_from_the_ear_that_heard_them(main, quick, means):
    assert " ".join(w.text for w in whisper_ear.with_am_or_pm(_words(main), quick.split())) == means


def test_a_number_word_inside_a_name_is_no_dose(ears, quiet_ledger):
    """For ceftriaxone the quick ear writes "gifts of three excellent"."""
    from WakeService.digits import agree, outside
    from WakeService.second_ear import Doubt
    quick = [Word(w, i * 0.3, i * 0.3 + 0.3, 1.0) for i, w in enumerate("give gifts of three excellent one gram".split())]
    assert outside(quick, [(0.3, 1.5)]) == "give gifts of - excellent one gram".split() and outside(quick, []) == [w.text for w in quick]
    assert agree("give ceftriaxone 1 g".split(), outside(quick, [(0.3, 1.5)]))
    left_out = [Word(w, i * 0.3, i * 0.3 + 0.3, 1.0) for i, w in enumerate("give aspirin seventy five daily".split())]
    for said in ("give paracetamol two tablets daily", "give amoxicillin three times a day", "give salbutamol six puffs", "give ors two sachets daily", "give atorvastatin one at night"):
        spoken = [Word(w, i * 0.3, i * 0.3 + 0.3, 1.0) for i, w in enumerate(said.split())]
        assert outside(spoken, [(0.3, 1.0)]) == said.split() and outside(spoken, [(0.3, 1.3)]) == said.split()  # review of 71a3a6b5: a dose hidden in a stretched name
    assert "seventy" in outside(left_out, [(0.3, 1.3)])  # Whisper stretched the name over a dose it didn't write
    unit = [Word(w, i * 0.3, i * 0.3 + 0.3, 1.0) for i, w in enumerate("give aspirin five mg".split())]
    assert "five" in outside(unit, [(0.3, 1.0)])

    class Names(Second):
        listed = {"ceftriaxone": {}}

        def compare(self, words, guesses, whisper=False):
            return None
    s = ears(["give gifts of three excellent"], whisper=lambda sound: [Word("give", 0, 0.05, 0.9), Word("ceftriaxone", 0.05, 0.5, 0.9)])
    s._second = Names()
    assert s.listen_once(5) == "give ceftriaxone" and s.take_numbers() == "give gifts of - excellent".split()
    d = Doubt(["give"], "gifts of three excellent".split(), "and aa bb now".split(), ["ceftriaxone"], more=[(3, 1, ["amikacin"], False)])
    assert d.places() == [(1, 5), (6, 8)]


@pytest.mark.parametrize("cut,means", [
    ((" Plan", " A-", " review"), "plan a minus review"), ((" type", " the", " mother", " is", " O-", " in", " notepad"), "type the mother is o negative in notepad"), ((" give", " two", " units", " of", " O-"), "give two units of o negative"),
    ((" blood", " group", " of", " this", " patient", " is", " AB-", " in"), "blood group of this patient is ab negative in"), ((" transfuse", " O-", " packed", " cells"), "transfuse o negative packed cells"), ((" type", " O-", " mother"), "type o negative mother"),
    ((" plan", " a", " B-", " transfusion"), "plan a b negative transfusion"), ((" Blood", " group", " O-", "."), "blood group o negative"), ((" AB+", " blood"), "ab positive blood"), ((" blood", " is", " O+"), "blood is o positive"), ((" grade", " A+"), "grade a plus"),
])
def test_the_sign_of_a_blood_group_is_never_lost(cut, means):
    """Review of db9af400: "the mother is O-" was written "the mother is o"."""
    assert " ".join(w.text for w in whisper_ear.whole_words(_pieces(*cut))) == means
