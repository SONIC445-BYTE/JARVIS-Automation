"""Listens a second time, for medicines, tests and places only.

The first listening writes the sentence but turns rare names into everyday words
("ceftriaxone" became "gifts of three excellent"). This one hears the same sound
again and may choose only from JARVIS's word list and some common words.

It is often right, and sometimes sure of the WRONG medicine (ceftriaxone heard as
cephalexin with 0.99 certainty). So it never changes a word. It can only raise a
doubt, and JARVIS asks.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Dict, List, Optional, Sequence

MODEL_NAME = "vosk-model-en-us-0.22-lgraph"
MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-en-us-0.22-lgraph.zip"

#: Two spellings of one medicine: one choice, not two.
SAME = {"frusemide": "furosemide", "lignocaine": "lidocaine", "adrenaline": "epinephrine", "noradrenaline": "norepinephrine",
        "salbutamol": "albuterol", "paracetamol": "acetaminophen", "rifampin": "rifampicin", "acyclovir": "aciclovir", "amoxycillin": "amoxicillin",
        "glyburide": "glibenclamide", "pethidine": "meperidine", "cephalexin": "cefalexin", "thiopentone": "thiopental"}

#: So that ordinary speech has somewhere to go other than a medicine's name.
EVERYDAY = """a about after again all am an and any are as at back be bed before book bring but by call can check close come could
day did do does down eat eight evening every fever file find first five for forty four from get give go good had has have he her here
him his home hour how i if in is it last later list look make many me medicine message milligram minutes monday month more morning my
name need new next night nine no not note notepad now number of off old on one open or our out page patient people play please put
read ready remind report right room save say search second see send set seven she should show six sleep some start stop syrup tablet
take tell ten test than that the their them then there they thing this three time to today tomorrow turn twelve twenty two type up
us volume ward was water we week well what when where which will with work write yes yesterday you your""".split()


_ORDERS = {"type", "write", "note", "search", "find", "open", "close", "play", "remind", "set", "show", "tell", "call"}
_NUMBERS = ("One", "Two", "Three")


@dataclass
class Word:
    text: str
    start: float
    end: float
    sure: float = 0.0


@dataclass
class Doubt:
    """`said` may really be one of `options`."""
    before: List[str]
    said: List[str]
    after: List[str]
    options: List[str]
    sure: bool = False  # the first ear was certain of `said`
    more: List[tuple] = field(default_factory=list)  # later names: (start and end counted from the end, options, sure)

    def then(self, sentence: str) -> Optional["Doubt"]:
        """The next unsure name, in the sentence as it now stands. Places are
        counted from the end, because only words before them have changed."""
        if not self.more:
            return None
        words, (start, end, options, sure) = sentence.split(), self.more[0]
        a, b = len(words) - start, len(words) - end
        return Doubt(words[:a], words[a:b], words[b:], options, sure, self.more[1:])

    def without(self, names) -> Optional["Doubt"]:
        """The same doubt without names the person has just turned down."""
        left = [o for o in self.options if o not in names]
        return Doubt(self.before, self.said, self.after, left, self.sure, self.more) if left else None

    def with_word(self, option: str) -> str:
        return " ".join([*self.before, option, *self.after])

    def question(self) -> str:
        """With the whole sentence, so a word that got lost (a dose!) is noticed."""
        if len(self.options) == 1:
            return f"Did you say: {self.with_word(self.options[0])}? Say yes or no."
        return (f"I'm not sure of one word: {self.with_word('blank')}. Which is it? "
                + " ".join(f"{n}, {o}." for n, o in zip(_NUMBERS, self.options)) + " Or say none.")

    @staticmethod
    def refused(reply: str) -> bool:
        """A bare "no" or "none". "Cancel", "stop" and "no I said ..." are not that:
        after those nothing may run (review B1)."""
        return " ".join("".join(c if c.isalnum() else " " for c in (reply or "").lower()).split()) in (
            "no", "nope", "none", "none of them", "none of these", "neither", "no none")

    def answer(self, reply: str) -> Optional[str]:
        """The chosen name, or None for anything that isn't a clear choice."""
        said = [w for w in "".join(c if c.isalnum() else " " for c in (reply or "").lower()).split()
                if w not in ("the", "number", "please", "jarvis", "option", "it's", "its", "it", "is", "s")]
        if len(self.options) == 1 and " ".join(said) in ("yes", "yeah", "yes yes", "yep", "correct", "right", "yes right", "yes correct"):
            return self.options[0]
        if " ".join(said) in self.options:
            return " ".join(said)
        if len(self.options) > 1 and len(said) == 1:
            for n, words in enumerate((("one", "first", "1", "won"), ("two", "second", "2", "to", "too"), ("three", "third", "3"))):
                if said[0] in words and n < len(self.options):
                    return self.options[n]
        return None


def _sound(text: str) -> str:
    """A rough spelling of how it sounds, so "sefalexin" meets "cephalexin"."""
    text = text.lower()
    for a, b in (("ph", "f"), ("ck", "k"), ("qu", "kw"), ("x", "ks"), ("ce", "se"), ("ci", "si"), ("cy", "si"), ("c", "k"), ("z", "s"),
                 ("y", "i"), ("th", "t"), ("dh", "d"), ("bh", "b"), ("kh", "k"), ("gh", "g"), ("jh", "j"), ("w", "v"), ("oo", "u"), ("ee", "i")):
        text = text.replace(a, b)
    out = ""
    for ch in text:
        if ch.isalpha() and out[-1:] != ch:
            out += ch
    return out


def _alike(a: str, b: str) -> float:
    return SequenceMatcher(None, a, b).ratio()


def ways_to_hear(listed: Dict[str, dict]) -> Dict[str, List[str]]:
    """{what the ear writes: the names it may mean}. "jar gram" means Jhargram."""
    out: Dict[str, List[str]] = {name: [name] for name in listed}
    for name, about in listed.items():
        for text in about.get("as", ()):
            if text not in listed and text not in EVERYDAY:
                out.setdefault(text, []).append(name)
    return out


def _names(line: Sequence[Word], spoken: Dict[str, List[str]]) -> List[Word]:
    """The names in one guess, the longest first ("pleural effusion"). One sound
    may mean several names; they follow each other at the same time."""
    found, i = [], 0
    while i < len(line):
        for size in (5, 4, 3, 2, 1):
            part = line[i:i + size]
            text = " ".join(w.text for w in part)
            if len(part) == size and text in spoken and text not in EVERYDAY:
                found += [Word(name, part[0].start, part[-1].end) for name in spoken[text]]
                i += size
                break
        else:
            i += 1
    return found


def look_alikes(name: str, said: str, listed: Dict[str, dict], most: int = 2) -> List[str]:
    """Medicines that sound like the one heard, best match to the first ear's words first."""
    a, b, found = _sound(name), _sound(said), []
    for other, about in listed.items():
        if about["kind"] != "medicine" or other == name or " " in other or about["known"] < 10:
            continue
        s = _sound(other)
        near = _alike(a, s)
        if near >= 0.55:
            found.append((near + _alike(b, s) + min(about["known"], 40) / 400, other, s))
    out: List[str] = []
    for _, other, s in sorted(found, reverse=True):
        if s not in {_sound(x) for x in (name, *out)} and SAME.get(other, other) not in {SAME.get(x, x) for x in (name, *out)}:
            out.append(other)
    return out[:most]


def doubt(first: Sequence[Word], guesses: Sequence[Sequence[Word]], listed: Dict[str, dict],
          spoken: Optional[Dict[str, List[str]]] = None) -> Optional[Doubt]:
    """The listed names the second ear heard and the first ear didn't: the first
    one, with the next in `.more`.

    Tuned on the "tune" words of tools/speech_eval only: a short name, or a name
    that sounds nothing like words the first ear was sure of, is not worth a question.
    """
    if not first or not guesses:
        return None
    spoken = spoken if spoken is not None else ways_to_hear(listed)
    heard = " " + " ".join(w.text for w in first) + " "
    found, taken = [], 0
    for name in _names(guesses[0], spoken):
        if f" {name.text} " in heard or len(name.text) < 6 or name.end - name.start < 0.4:
            continue
        inside = [i for i, w in enumerate(first) if name.start < (w.start + w.end) / 2 < name.end]
        if not inside or inside[0] < taken:
            continue
        a, b = inside[0], inside[-1] + 1
        if a == 0 and first[0].text in _ORDERS:
            continue  # "type please" is not diabetes
        said = [w.text for w in first[a:b]]
        bones = ["".join(c for c in _sound(t) if c not in "aeiou") for t in ("".join(said), name.text)]
        sure, alike = min(w.sure for w in first[a:b]), _alike(*bones)
        if sure >= 1.0 and alike < 0.6:
            continue
        if listed[name.text]["kind"] == "condition" and (sure >= 0.99 or alike < 0.5):
            continue  # illnesses sound like ordinary speech the most ("bleeding", "plague")
        options = [name.text]
        for line in guesses:
            for other in _names(line, spoken):
                if min(other.end, name.end) - max(other.start, name.start) > 0.5 * (name.end - name.start):
                    options.append(other.text)
        if listed[name.text]["kind"] == "medicine":
            options += look_alikes(name.text, " ".join(said), listed)
        options = list({SAME.get(x, x): x for x in reversed(options)}.values())[::-1]  # one choice for each medicine
        found.append((a, b, options[:3], sure >= 0.99))
        taken = b
    if not found:
        return None
    text = [w.text for w in first]
    a, b, options, sure = found[0]
    return Doubt(text[:a], text[a:b], text[b:], options, sure,
                 more=[(len(text) - x, len(text) - y, o, sure_too) for x, y, o, sure_too in found[1:3]])


class Timed:
    """A Vosk ear whose word times start at 0 for every sentence. Vosk counts on
    from one sentence to the next, and the two ears don't hear the same amount."""

    def __init__(self, ear):
        self.ear, self._fed, self._start = ear, 0, 0

    def begin(self) -> None:
        self.ear.Reset()
        self._start = self._fed

    def accept(self, sound: bytes) -> bool:
        self._fed += len(sound) // 2
        return self.ear.AcceptWaveform(sound)

    def words(self, answer: dict) -> List[Word]:
        t = self._start / 16000
        return [Word(w["word"], w["start"] - t, w["end"] - t, w.get("conf", 0.0)) for w in answer.get("result", [])]


class SecondEar:
    """Never raises while listening: if anything is wrong, JARVIS has one ear."""

    def __init__(self, model_dir: Path, listed: Optional[Dict[str, dict]] = None, model=None):
        from vosk import KaldiRecognizer, Model
        if listed is None:
            from AgentCore.vocabulary import listen_for
            listed = listen_for()
        model = model or Model(str(model_dir / MODEL_NAME))
        self.listed = listed
        self.spoken = ways_to_hear(listed)
        known = sorted(w for w in self.spoken if all(model.vosk_model_find_word(p) >= 0 for p in w.split()))
        self.knows = len({name for w in known for name in self.spoken[w]})
        ear = KaldiRecognizer(model, 16000, json.dumps(known + EVERYDAY + ["[unk]"]))
        ear.SetWords(True)
        ear.SetMaxAlternatives(10)
        self._ear = Timed(ear)

    def doubt(self, first: Sequence[Word], sound: bytes) -> Optional[Doubt]:
        try:
            self._ear.begin()
            self._ear.accept(sound)
            answer = json.loads(self._ear.ear.FinalResult())
            return doubt(first, [self._ear.words(a) for a in answer.get("alternatives", [])], self.listed, self.spoken)
        except Exception as e:
            print(f"[Second ear] not used this time: {type(e).__name__}")
            return None
