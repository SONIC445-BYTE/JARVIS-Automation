"""The main ear for whole sentences: OpenAI's Whisper (MIT licence), run by
faster-whisper on this PC's processor. No sound leaves the PC.

Measured with computer voices in silence (speech-eval runs 51278849293 and
51300432102), each with the second ear behind it, counted the same way:

                                              the ear before (Vosk 0.22)   Whisper small.en
  300 sentences with a rare name (Indian English):
    the name right, at once or after a question        169                     243
    the whole note exact                                83                     158
  240 orders, done as meant (runs 51285769236, 51294992302)
                                                       170                     205
  70 whole medicine orders, exact                       16                      30
  on real Windows: ready to hear after            16 to 28 s          1 s (the quick ear), 4 s
                   memory                       about 4.9 GB            about 0.7 GB

It hears a finished sentence, not words as they come, so a small Vosk ear listens
for the end of the sentence and for short answers (local_stt.py). On silence it
invents words, so it is only used when the small ear heard someone speak.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import urllib.request
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

try:
    from .second_ear import Word
except ImportError:  # tools/speech_eval loads this file by itself: the package wants Windows parts
    from second_ear import Word

NAME = "whisper-small.en"
#: One fixed version of https://huggingface.co/Systran/faster-whisper-small.en, checked by hash.
ADDRESS = "https://huggingface.co/Systran/faster-whisper-small.en/resolve/{revision}/{file}"
REVISION = "d1d751a5f8271d482d14ca55d9e2deeebbae577f"
FILES = {"config.json": "666a9605530ac1f61fa8177f3702b4dacec9966749e42610839fcc32661d5fae",
         "tokenizer.json": "929c5252409436dce1b38a75d1abbcb5e132d170d8e324e4e04ed915fa2d22df",
         "vocabulary.txt": "ff77588746d3a2595d32ab5b69ffd7b95ce2441ac57533cb66fc3eb575a115cf",
         "model.bin": "62b2a45b05ee59acb4a5341b33ee35e041395d378d418a18acfe4c9e768ee37a"}
SIZE = "484 MB"


_SIGNS = {"%": "percent", "+": "plus", "&": "and", "\u00b0": "degrees", "\u20b9": "rupees", "=": "equals", "\u00d7": "times", "\u00f7": "divided by", ">": "greater than", "<": "less than", "\u2265": "at least", "\u2264": "at most"}


def as_spoken(text: str) -> str:
    """Whisper writes "Open Notepad, please." and "6:30 p.m."; JARVIS reads small
    letters without full stops, as its orders were written for: "open notepad please"."""
    text = text.lower().replace("\u2019", "'").replace("\u2013", "-").replace("\u2212", "-")
    # A sign or a point that is lost changes a dose, so each becomes a word or stays.
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d)|\d{2},\d)", "", text)          # 5,000 and 1,00,000
    text = re.sub(r"(?<![\w.])\.(?=\d)", "0.", text)                        # .5 mg
    text = re.sub(r"(?<!\S)-(?=[\d])", " minus ", text)                     # -2.5
    text = re.sub(r"(?<![\w.-])(\d{1,3}(?:\.\d+)?)-(\d{1,3}(?:\.\d+)?)(?![\d-])", r"\1 to \2", text)  # 5-7 days, not 1-0-1
    text = re.sub(r"(?<=\d)(mg|mcg|ml|g|kg|iu|cm|mm|units?|tablets?|days?)\b", r" \1", text)  # 500mg
    text = re.sub(r"\b([a-z]{4,})(\d{2,})\b", r"\1 \2", text)                # urea96
    text = re.sub(r"\b(mg|mcg|g|ml|units?|mmol|iu)/(dl|l|ml|kg|min|hr|h|day|hour|minute)\b", r"\1 per \2", text)
    text = re.sub(r"(?<= per kg)/(day|hour|hr|h|min|minute|dose)\b", r" per \1", text)  # mg/kg/day
    text = re.sub(r"(?<![\w])(a|b|ab|o)([+-])(?![\w-])(?=[^\w]*$|\s+(?:blood|group|positive|negative))|(?<=group )(a|b|ab|o)\s?([+-])(?![\w-])", lambda m: (m[1] or m[3]) + (" positive" if (m[2] or m[4]) == "+" else " negative"), text)  # blood groups
    for sign, word in _SIGNS.items():
        text = text.replace(sign, f" {word} ")
    text = re.sub(r"(?<=\d)\s?([ap])\.?\s?m\b\.?", r" \1m", text)          # 5pm, 5 p.m.
    text = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", text)
    text = re.sub(r"\b([1-9]|1[0-2])\.?([0-5]\d) ([ap]m)\b", r"\1:\2 \3", text)  # 630 am, 6.30 pm
    text = re.sub(r"[^\w'.:/ ]", " ", text)
    text = re.sub(r"(?<!\d)[.:/]|[.:/](?!\d)", " ", text)  # only inside numbers: 2.5, 6:30, 120/80
    return " ".join(text.split())


def spoken_until(audio) -> float:
    """Seconds until the last loud fifth of a second. In a loud room this is the end; after
    a slammed door ordinary speech counts as quiet, so this is never used by itself."""
    import numpy as np
    size = 3200
    levels = [float(np.sqrt(np.mean(audio[i:i + size] ** 2))) for i in range(0, len(audio), size)]
    loud = [i for i, x in enumerate(levels) if x >= 0.2 * max(levels)] if levels else []
    return (loud[-1] + 1) * size / 16000 if loud else 0.0


_SETS_A_TIME = {"set", "remind", "wake", "alarm", "reminder", "push", "move", "shift", "postpone", "reschedule", "book", "give", "open", "make"}
_FIRST = {"type", "write", "note", "calculate", "open", "close", "set", "remind", "search", "play", "send"}
_THIS_PATIENT = re.compile(r"note for (?:the|this|these|his) (?:station|patience|patients|passion|space in|patient)$")


def once(words: List[Word], quick: Sequence[str] = (), until: float = 0.0) -> List[Word]:
    """Given only the length of the sentence, Whisper sometimes writes it again and again:
    "close tab close tab". One copy, if the whole is nothing but copies."""
    texts = [w.text for w in words]
    for size in range(1, len(texts) // 2 + 1):
        # The last copy may be cut off, even inside a number: "... times 4 calculate 2".
        if all(texts[i] == texts[i % size] for i in range(len(texts) - 1)) and texts[(len(texts) - 1) % size].startswith(texts[-1]) and (size >= 4 or len(texts) % size == 0):
            return words[:size]
    # "type do not start insulin today" three times over and then "thank you for watching":
    # copies at the start, something else at the end, and the quick ear heard one sentence.
    for size in range(4, len(texts) // 2 + 1):
        if texts[:size] == texts[size:2 * size] and quick and len(quick) < 1.5 * size:
            if quick[-1] == texts[size - 1]:  # else more was said: "... to penicillin"
                return words[:size]
            copies = next(n for n in range(2, len(texts) + 1) if texts[n * size:(n + 1) * size] != texts[:size])
            if copies > 2:  # nobody says it three times while the quick ear hears it once
                rest = words[copies * size:]
                # The rest stays if the quick ear heard any word of it: "before surgery", not "thank you for watching".
                return words[:size] + (rest if {w.text for w in rest} & (set(quick) - set(texts[:size])) else [])
    if len(texts) > 4 and texts[-1] == texts[0] and texts[0] in _FIRST and quick and quick[-1] != texts[-1] and words[-1].start >= until > 0:
        # It had just begun again: "type fever in notepad type". But "type leave the wound
        # open" may end like it began: only a word after the quick ear's last one is made up.
        return words[:-1]
    return words


def whole_words(pieces) -> List[Word]:
    """Whisper's library cuts "2.5" into " 2" and ".5", and "120/80" into three. A piece
    that doesn't begin with a space belongs to the word before it."""
    out: List[Word] = []
    for p in pieces:
        if out and not p.word[:1].isspace():
            out[-1] = Word(out[-1].text + p.word, out[-1].start, float(p.end), min(out[-1].sure, float(p.probability)))
        else:
            out.append(Word(p.word, float(p.start), float(p.end), float(p.probability)))
    said = [w.text.strip().lower().rstrip(".,;:!?") for w in out]
    for i, w in enumerate(out):  # "O-" is a blood group, and its sign is never dropped; "plan A-" isn't one
        if i and re.fullmatch(r"(?:a|b|ab|o)[+-]", said[i]) and said[i - 1] in ("plan", "grade", "section", "option", "part") and not {"blood", "group"} & set(said):
            out[i] = Word(" " + said[i][:-1] + (" plus" if said[i][-1] == "+" else " minus"), w.start, w.end, w.sure)
    return [Word(piece, w.start, w.end, w.sure) for w in out for piece in as_spoken(w.text).split()]


def sentence(words: List[Word], sound: bytes, until: float = 0.0, quick: Sequence[str] = ()) -> Tuple[str, List[Word]]:
    """The sentence without what Whisper made up after its end: "one" became "1 thanks for
    watching". The end is the last word the quick ear heard (`until`) or the last loud
    sound, whichever is later: a soft ending is still the sentence. `quick`: that ear's words;
    a slip that could also be right is put right only if it heard so too."""
    import numpy as np
    end = max(until + 0.5 if until else 0.0, spoken_until(np.frombuffer(sound, dtype="int16").astype("float32") / 32768) + 0.3)
    words = tidy(once([w for w in words if w.start <= end], quick, until), quick)
    return " ".join(w.text for w in words), words


def with_am_or_pm(words: List[Word], quick: List[str]) -> List[Word]:
    """Whisper often loses the "a" of "six thirty am" and writes "630m"; the quick ear
    doesn't. Only for a time ("at", "for", ... before it) at the end of an order that sets
    one, and only if the quick ear ended with it: "potassium 3.21" is no time."""
    half = "".join(quick[-2:]) if quick[-1:] == ["m"] else (quick or [""])[-1]
    if half not in ("am", "pm") or not words or words[-1].text in ("am", "pm"):
        return words
    if words[0].text not in _SETS_A_TIME:
        return words
    last, rest = words[-1], words[:-1]
    if last.text in ("m", "n", "him", "in", "um") and rest:
        last, rest = Word(rest[-1].text, rest[-1].start, last.end, rest[-1].sure), rest[:-1]
    time = re.fullmatch(r"(\d{1,2})(?:[:.]?([0-5]\d))?[mn]?", last.text)
    apart = bool(rest) and re.fullmatch(r"[0-5]\d", last.text) and re.fullmatch(r"\d|1[0-2]", rest[-1].text)  # "6 30"
    before = rest[-2 if apart else -1].text if len(rest) > bool(apart) else ""
    if before not in ("at", "for", "by", "till", "until", "to"):
        return words
    if apart:
        return [*rest, last, Word(half, last.end, last.end, last.sure)]
    if not time or not 1 <= int(time[1]) <= 12:
        return words
    middle = (last.start + last.end) / 2
    return [*rest, Word(time[1] + (f":{time[2]}" if time[2] else ""), last.start, middle, last.sure), Word(half, middle, last.end, last.sure)]


def tidy(words: List[Word], quick: Sequence[str] = ()) -> List[Word]:
    """Times and one app, as the orders expect them: "5 p m" is "5 pm", "at 6a" is "at 6 am",
    "open what's up" is "open whatsapp", "tape ... in notepad" is "type ... in notepad";
    and doctors make ward rounds, not word rounds."""
    if len(words) > 3 and words[0].text in ("1", "one") and words[1].text in ("type", "write", "note") and quick and quick[0] == words[1].text:
        words = words[1:]  # "1 type the patient ...": a breath before the first word; the quick ear began with "type"
    if words and words[0].text in ("tape", "types", "typed") and re.search(r"\b(?:in|into) (?:the )?(?:notepad|editor)$", " ".join(w.text for w in words)):
        words = [Word("type", words[0].start, words[0].end, words[0].sure), *words[1:]]
    # "note for the station temperature 38.5": one in ten notes for a patient began so. But a
    # note for the station must not land in a patient's record, so the other ear decides.
    for n in (5, 4) if "for this patient" in " ".join(quick[:6]) else ():
        if _THIS_PATIENT.match(" ".join(w.text for w in words[:n])):
            words = [*words[:2], Word("this", words[2].start, words[2].end, words[2].sure), Word("patient", words[3].start, words[n - 1].end, words[3].sure), *words[n:]]
            break
    if len(words) > 3 and words[0].text == "type" and (words[-2].text, words[-1].text) == ("and", "notepad") and "in" in quick[-3:]:
        words = [*words[:-2], Word("in", words[-2].start, words[-2].end, words[-2].sure), words[-1]]
    out: List[Word] = []
    for w in words:
        before = out[-1].text if out else ""
        if w.text == "m" and before in ("a", "p") and len(out) > 1 and re.fullmatch(r"\d{1,2}(?::\d\d)?", out[-2].text):
            out[-1] = Word(before + "m", out[-1].start, w.end, min(out[-1].sure, w.sure))
        elif re.fullmatch(r"\d{1,2}(?::\d\d)?a", w.text) and before in ("at", "for", "by", "until", "till", "before", "after"):  # not "stage 3a", "bed 6a"
            out += [Word(w.text[:-1], w.start, w.end, w.sure), Word("am", w.start, w.end, w.sure)]
        elif w.text == "up" and before == "what's" and len(out) > 1 and out[-2].text in ("open", "close", "launch", "start", "on", "in"):
            out[-1] = Word("whatsapp", out[-1].start, w.end, min(out[-1].sure, w.sure))
        elif w.text in ("round", "rounds") and before == "word":
            out[-1:] = [Word("ward", out[-1].start, out[-1].end, out[-1].sure), w]
        else:
            out.append(w)
    return out


def _good(path: Path, sha: str) -> bool:
    if not path.exists():
        return False
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for piece in iter(lambda: f.read(1 << 20), b""):
            h.update(piece)
    return h.hexdigest() == sha


def fetch(models: Path) -> Path:
    """Once, at the first start. A file counts only if it is exactly the known one."""
    home = models / NAME
    done = home / "complete.json"
    try:
        if json.loads(done.read_text()) == {"revision": REVISION, "files": FILES} and all((home / n).is_file() for n in FILES):
            return home
    except (OSError, ValueError):
        pass
    home.mkdir(parents=True, exist_ok=True)
    for name, sha in FILES.items():
        if _good(home / name, sha):
            continue
        print(f"[Ear] fetching {name}" + (f" ({SIZE}, this can take a while)" if name == "model.bin" else ""))
        part = home / (name + ".part")
        urllib.request.urlretrieve(ADDRESS.format(revision=REVISION, file=name), part)
        if not _good(part, sha):
            part.unlink(missing_ok=True)
            raise OSError(f"{name} isn't the file I know, so I don't use it")
        os.replace(part, home / name)
    done.write_text(json.dumps({"revision": REVISION, "files": FILES}))
    return home


class WhisperEar:
    """`prompt`: words it may expect. `window`: "fit" looks only at the sentence and
    `margin` seconds after it, not at the 30 seconds Whisper usually fills up with silence."""

    def __init__(self, models: Path, threads: int = 0, source: str = "", prompt: str = "", beam: int = 5, window: str = "fit", margin: float = 2.0):
        from faster_whisper import WhisperModel

        class Fitted(WhisperModel):
            frames = 3000

            def encode(self, features):
                return super().encode(features[..., :self.frames])
        home = source or str(fetch(models))
        try:
            self._model = Fitted(home, device="cpu", compute_type="int8", cpu_threads=threads or min(8, os.cpu_count() or 4))
        except Exception:
            if not source:  # perhaps a damaged file: every hash is checked again at the next start
                (Path(home) / "complete.json").unlink(missing_ok=True)
            raise
        self._prompt, self._beam, self._fit, self._margin = prompt or None, beam, window == "fit", margin
        self._one_at_a_time = threading.Lock()

    def hear(self, sound: bytes, until: float = 0.0) -> Tuple[str, List[Word]]:
        """(the sentence, its words with their times). 16 kHz, 16 bit, one channel."""
        return sentence(self.listen(sound), sound, until)

    def listen(self, sound: bytes, wanted: Optional[Callable[[], bool]] = None) -> List[Word]:
        """Every word Whisper writes, invented ones too (see `sentence`). `wanted`: asked
        when it is this sound's turn; no work is done for a sentence that went on."""
        with self._one_at_a_time:
            return self._listen(sound) if wanted is None or wanted() else []

    def _listen(self, sound: bytes) -> List[Word]:
        import numpy as np
        audio = np.frombuffer(sound, dtype="int16").astype("float32") / 32768
        self._model.frames = min(3000, max(500, int(len(audio) / 160 + 100 * self._margin) // 2 * 2)) if self._fit else 3000
        parts, _ = self._model.transcribe(audio, language="en", beam_size=self._beam, temperature=0.0, word_timestamps=True, condition_on_previous_text=False,
                                          initial_prompt=self._prompt, max_new_tokens=20 + len(audio) // 2000)  # 8 pieces of words a second is more than anyone says
        return whole_words(w for p in parts for w in p.words or [])
