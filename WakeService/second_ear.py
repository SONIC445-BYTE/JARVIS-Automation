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
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

try:
    from .answers import RIGHT_NAME
except ImportError:  # tools/speech_eval loads this file by itself: the package wants Windows parts
    from answers import RIGHT_NAME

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

    @property
    def about_a_number(self) -> bool:
        """The ears heard different numbers (digits.py). Asked one at a time, with yes or
        no: to "One, 2. Two, 3." the answer "two" would mean either."""
        return all(re.fullmatch(r"\d[\d.:/ ]*", o) for o in self.options)

    def next_option(self) -> Optional["Doubt"]:
        return Doubt(self.before, self.said, self.after, self.options[1:], self.sure, self.more) if len(self.options) > 1 else None

    def question(self) -> str:
        """With the whole sentence, so a word that got lost (a dose!) is noticed."""
        if self.about_a_number:
            return f"Let me check the number. Did you say: {self.with_word(self.options[0])}? Say yes or no."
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
        if (len(self.options) == 1 or self.about_a_number) and " ".join(said) in RIGHT_NAME:
            return self.options[0]
        if self.about_a_number:
            return None
        if " ".join(said) in self.options:
            return " ".join(said)
        if len(self.options) > 1 and len(said) == 1:
            three = ("three", "third", "3") + (("free", "tree") if len(self.options) == 3 else ())  # as the hearing test heard it
            for n, words in enumerate((("one", "first", "1", "won"), ("two", "second", "2", "to", "too"), three)):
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
    return {**{name: [name] for name in listed}, **only_by_sound(listed)}


def only_by_sound(listed: Dict[str, dict]) -> Dict[str, List[str]]:
    """The same for names the model has no pronunciation for, by what it writes
    when it hears them."""
    out: Dict[str, List[str]] = {}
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
    one, with the next in `.more`."""
    return _question(first, _hidden(first, guesses, listed, spoken if spoken is not None else ways_to_hear(listed)))


Hidden = Tuple[int, int, List[str], bool]  # first and last word (first ear), the names it may be, was the first ear sure


def _worth_asking(said: str, name: str, kind: str, sure: float, long: float, whisper: bool) -> bool:
    """Tuned on the "tune" words of tools/speech_eval only. How sure an ear says it is
    means different things: Vosk says 1.0 of most words; Whisper is below 0.7 for nine in
    ten names it got wrong, and above 0.7 for three in four words it got right."""
    a, b = _sound(said), _sound(name)
    bones = _alike(*("".join(c for c in s if c not in "aeiou") for s in (a, b)))
    if not whisper:
        if len(name) < 6 or long < 0.4 or sure >= 1.0 and bones < 0.6:
            return False
        return kind != "condition" or sure < 0.99 and bones >= 0.5  # illnesses sound like ordinary speech the most ("bleeding", "plague")
    alike = max(bones, _alike(a, b))
    if len(name) < 5 or long < (0.25 if sure < SURE else 0.4):
        return False
    return alike >= (LOW if sure < SURE else MIDDLE if sure < VERY_SURE else HIGH)


#: For Whisper: how alike the words and the name must sound, by how sure it was.
SURE, VERY_SURE, LOW, MIDDLE, HIGH = 0.8, 0.9, 0.5, 0.75, 0.95


def _trim(first: Sequence[Word], a: int, b: int, name: Word, line: Sequence[Word]) -> Tuple[int, int]:
    """Leaves out a word at the edge that the second ear heard too, just beside the name:
    the "for" in "jarragram for" must not be lost when Jhargram is put in."""
    after = next((w.text for w in line if w.start >= name.end - 0.01), "")
    before = next((w.text for w in reversed(line) if w.end <= name.start + 0.01), "")
    if b - a > 1 and first[b - 1].text == after:
        b -= 1
    if b - a > 1 and first[a].text == before:
        a += 1
    return a, b


#: Little words that belong to the sentence, not to a name beside them.
_LITTLE = {"a", "an", "and", "at", "by", "for", "from", "in", "is", "it", "of", "on", "or", "the", "to", "was", "with"}


def _edges(first: Sequence[Word], a: int, b: int, options: Sequence[str]) -> Tuple[int, int]:
    """The same for a little word that is no part of the name: "refer to jarragram for x
    ray" once became "refer to jhargram x ray". In "sephirox on" the "on" is the end of
    cefuroxime, misheard, and must go. So a little word stays in the sentence only if the
    rest sounds clearly more like a name without it, and the name has no such sound there."""
    alike = str.maketrans("dmv", "tnf")

    def near(x: int, y: int) -> Tuple[float, str]:
        said = _sound("".join(w.text for w in first[x:y]))
        return max((_alike(said, _sound(o)), o) for o in options)

    def stranger(word: str, name: str, last: bool) -> bool:
        sounds = [c for c in _sound(word).translate(alike) if c not in "aeiou"]
        there = _sound(name).translate(alike)
        return bool(sounds) and (sounds[-1] not in there[-2:] if last else sounds[0] not in there[:2])
    if b - a > 1 and re.fullmatch(r"\d+[.:/]\d+|\d{2,}", first[b - 1].text):
        b -= 1  # "create a 97.1" is creatinine and a number; "create a 9" is all creatinine
    if b - a > 1 and first[b - 1].text in _LITTLE:
        without, name = near(a, b - 1)
        if without >= near(a, b)[0] + 0.05 and stranger(first[b - 1].text, name, True):
            b -= 1
    if b - a > 1 and first[a].text in _LITTLE:
        without, name = near(a + 1, b)
        if without >= near(a, b)[0] + 0.05 and stranger(first[a].text, name, False):
            a += 1
    return a, b


def _hidden(first: Sequence[Word], guesses: Sequence[Sequence[Word]], listed: Dict[str, dict], spoken: Dict[str, List[str]], whisper: bool = False) -> List[Hidden]:
    if not first or not guesses:
        return []
    heard = " " + " ".join(w.text for w in first) + " "
    found, taken = [], 0
    for name in _names(guesses[0], spoken):
        if f" {name.text} " in heard:
            continue
        inside = [i for i, w in enumerate(first) if name.start < (w.start + w.end) / 2 < name.end]
        if not inside or inside[0] < taken:
            continue
        a, b = inside[0], inside[-1] + 1
        if a == 0 and first[0].text in _ORDERS:
            continue  # "type please" is not diabetes
        if whisper:
            a, b = _trim(first, a, b, name, guesses[0])
        said = [w.text for w in first[a:b]]
        sure = min(w.sure for w in first[a:b])
        if not _worth_asking("".join(said), name.text, listed[name.text]["kind"], sure, name.end - name.start, whisper):
            continue
        options = [name.text]
        for line in guesses:
            for other in _names(line, spoken):
                if min(other.end, name.end) - max(other.start, name.start) > 0.5 * (name.end - name.start):
                    options.append(other.text)
        if listed[name.text]["kind"] == "medicine":
            options += look_alikes(name.text, " ".join(said), listed)
        if " ".join(said) in listed:  # the first ear wrote a name of the list itself: that is the likeliest
            options.insert(0, " ".join(said))
        one_each: Dict[str, str] = {}  # one choice for each medicine, the likeliest first
        for x in options:
            one_each.setdefault(SAME.get(x, x), x)
        options = list(one_each.values())
        found.append((a, b, options[:3], sure >= (VERY_SURE if whisper else 0.99)))
        taken = b
    return found


def _bones(sound: str) -> str:
    return "".join(c for c in sound if c not in "aeiou")


def _pairs(sound: str) -> set:
    return {sound[i:i + 2] for i in range(len(sound) - 1)}


class SoundsLike:
    """The listed names that sound like a word that doesn't exist. Whisper writes names
    it doesn't know as it hears them: "jarragram" for Jhargram, "bilobin" for bilirubin."""

    #: Tuned on the "tune" words: finds a quarter of the names nobody noticed there, a
    #: third of those among the "test" words, and asks once more in 280 ordinary sentences.
    LEAST = 0.72

    def __init__(self, listed: Dict[str, dict]):
        self._names = [(n, s, _bones(s), _pairs(s)) for n in listed if len(n) >= 5 for s in (_sound(n),)]

    def names(self, said: str) -> List[Tuple[float, str]]:
        a = _sound(said)
        bones, pairs, out = _bones(a), _pairs(a), []
        for name, s, b, p in self._names:
            if abs(len(s) - len(a)) <= max(4, len(a) // 2) and 3 * len(pairs & p) >= min(len(pairs), len(p)):
                near = (_alike(a, s) + _alike(bones, b)) / 2
                if near >= self.LEAST:
                    out.append((near, name))
        return sorted(out, reverse=True)[:3]

    def hidden(self, first: Sequence[Word], made_up: Callable[[str], bool]) -> List[Hidden]:
        """Each made-up word, alone or with neighbours the ear was unsure of too."""
        out: List[Hidden] = []
        heard = f" {' '.join(w.text for w in first)} "
        for i, w in enumerate(first):
            if len(w.text) < 4 or w.text in _ORDERS or any(c.isdigit() for c in w.text) or not made_up(w.text):
                continue
            best: Dict[str, Tuple[float, int, int]] = {}
            for a, b in ((i, i + 1), (i - 1, i + 1), (i, i + 2), (i - 1, i + 2), (i - 2, i + 1)):
                if a < 0 or b > len(first) or any(j != i and (first[j].sure >= SURE or first[j].text in _ORDERS or first[j].text == "notepad") for j in range(a, b)):
                    continue
                for near, name in self.names("".join(x.text for x in first[a:b])):
                    near -= 0.03 * (b - a - 1)
                    if near >= self.LEAST and near > best.get(name, (0.0,))[0] and f" {name} " not in heard:
                        best[name] = (near, a, b)
            if best:
                order = sorted(best, key=lambda n: best[n], reverse=True)
                _, a, b = best[order[0]]
                if not out or a >= out[-1][1]:
                    out.append((a, b, order[:3], False))
        return out


def _add_by_likeness(found: List[Hidden], like: List[Hidden]) -> List[Hidden]:
    """In the same place, the name that sounds most like the words goes first."""
    out = list(found)
    for a, b, options, sure in like:
        same = [i for i, (x, y, _, _) in enumerate(out) if x < b and a < y]
        if not same:
            out.append((a, b, options, sure))
        else:
            x, y, theirs, sure_too = out[same[0]]
            out[same[0]] = (min(a, x), max(b, y), list(dict.fromkeys(options[:1] + theirs + options[1:]))[:3], sure_too and sure)
    return sorted(out)


def _together(known: List[Hidden], by_sound: List[Hidden], first: Sequence[Word], listed: Dict[str, dict]) -> List[Hidden]:
    """What both listenings found. In the same place, the second adds one choice.
    Where the first ear itself wrote a listed name, a mere likeness doesn't count."""
    out = list(known)
    for a, b, options, sure in by_sound:
        if any(w.text in listed for w in first[a:b]):
            continue
        same = [i for i, (x, y, _, _) in enumerate(out) if x < b and a < y]
        if not same:
            out.append((a, b, options, sure))
        elif options[0] not in out[same[0]][2]:
            x, y, theirs, sure_too = out[same[0]]
            out[same[0]] = (x, y, theirs[:2] + options[:1], sure_too)
    return sorted(out)


def with_numbers(first: Sequence[Word], found: List[Hidden], numbers: Sequence[tuple]) -> Optional[Doubt]:
    """Names and numbers in one row of questions, in the order they were said."""
    apart = [(a, b, options, False) for a, b, options in numbers if not any(x < b and a < y for x, y, _, _ in found)]
    return _question(first, sorted([*found, *apart]))


def _question(first: Sequence[Word], found: List[Hidden]) -> Optional[Doubt]:
    if not found:
        return None
    text = [w.text for w in first]
    found = [(*_edges(first, a, b, options), options, sure) for a, b, options, sure in found]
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
        self._like = SoundsLike(listed)
        self.is_a_word = lambda w: model.vosk_model_find_word(w) >= 0  # an ordinary word, or something Whisper made up?
        # Two listenings. With both kinds of names in one, the ear offered the right
        # one of 59 ordinary medicine names 62 times instead of 100 (runs 51250371518 and
        # 51253071524): thousands of phrases of everyday words drowned them.
        self._ears = []
        names = set()
        for spoken in ({n: [n] for n in listed}, only_by_sound(listed)):
            known = sorted(w for w in spoken if all(model.vosk_model_find_word(p) >= 0 for p in w.split()))
            names |= {name for w in known for name in spoken[w]}
            if not known:
                continue
            ear = KaldiRecognizer(model, 16000, json.dumps(known + EVERYDAY + ["[unk]"]))
            ear.SetWords(True)
            ear.SetMaxAlternatives(10)
            self._ears.append((Timed(ear), spoken))
        self.knows = len(names)

    def begin(self) -> None:
        for ear, _ in self._ears:
            ear.begin()

    def accept(self, sound: bytes) -> None:
        """A piece of the sentence, while it is still being spoken."""
        for ear, _ in self._ears:
            ear.accept(sound)

    def guesses(self) -> List[List[List[Word]]]:
        """What each of the two listenings may have heard since begin(), best first."""
        return [[ear.words(a) for a in json.loads(ear.ear.FinalResult()).get("alternatives", [])] for ear, _ in self._ears]

    def compare(self, first: Sequence[Word], guesses: List[List[List[Word]]], whisper: bool = False, numbers: Sequence[tuple] = ()) -> Optional[Doubt]:
        """`whisper`: the first ear was Whisper, so its certainty is read differently.
        `numbers`: where the ears heard different numbers (digits.py)."""
        found = [_hidden(first, lines, self.listed, spoken, whisper) for lines, (_, spoken) in zip(guesses, self._ears)]
        together = _together(found[0], found[1] if len(found) > 1 else [], first, self.listed) if found else []
        if whisper:
            together = _add_by_likeness(together, self._like.hidden(first, lambda w: not self.is_a_word(w)))
        return with_numbers(first, together, numbers)

    def doubt(self, first: Sequence[Word], sound: bytes, whisper: bool = False, numbers: Sequence[tuple] = ()) -> Optional[Doubt]:
        try:
            self.begin()
            self.accept(sound)
            return self.compare(first, self.guesses(), whisper, numbers)
        except Exception as e:
            print(f"[Second ear] not used this time: {type(e).__name__}")
            return None
