"""The main ear for whole sentences: OpenAI's Whisper (MIT licence), run by
faster-whisper on this PC's processor. No sound leaves the PC.

Measured with 300 test sentences and five Indian-English computer voices
(speech-eval run 51278849293), each with the second ear behind it:

                                  the ear before (Vosk 0.22)   Whisper small.en
  name right, at once or asked              169                      257
  whole note exact                           83                      162
  memory                                 about 5 GB               about 1.5 GB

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
from typing import List, Tuple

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


def as_spoken(text: str) -> str:
    """Whisper writes "Open Notepad, please." and "6:30 p.m."; JARVIS reads small
    letters without full stops, as its orders were written for: "open notepad please"."""
    text = text.lower().replace("\u2019", "'").replace("%", " percent ")
    text = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", text)
    text = re.sub(r"[^\w'.:/ ]", " ", text)
    text = re.sub(r"(?<!\d)[.:/]|[.:/](?!\d)", " ", text)  # only inside numbers: 2.5, 6:30, 120/80
    return " ".join(text.split())


def once(words: List[Word]) -> List[Word]:
    """Given only the length of the sentence, Whisper sometimes writes it again and again:
    "close tab close tab". One copy, if the whole is nothing but copies."""
    texts = [w.text for w in words]
    for size in range(1, len(texts) // 2 + 1):
        if all(texts[i] == texts[i % size] for i in range(len(texts))) and (size >= 4 or len(texts) % size == 0):
            return words[:size]
    return words


def tidy(words: List[Word]) -> List[Word]:
    """Times and one app, as the orders expect them: "5 p m" is "5 pm", "6a" is "6 am",
    "open what's up" is "open whatsapp"."""
    out: List[Word] = []
    for w in words:
        before = out[-1].text if out else ""
        if w.text == "m" and before in ("a", "p") and len(out) > 1 and re.fullmatch(r"\d{1,2}(?::\d\d)?", out[-2].text):
            out[-1] = Word(before + "m", out[-1].start, w.end, min(out[-1].sure, w.sure))
        elif re.fullmatch(r"\d{1,2}(?::\d\d)?a", w.text):
            out += [Word(w.text[:-1], w.start, w.end, w.sure), Word("am", w.start, w.end, w.sure)]
        elif w.text == "up" and before == "what's" and len(out) > 1 and out[-2].text in ("open", "close", "launch", "start", "on", "in"):
            out[-1] = Word("whatsapp", out[-1].start, w.end, min(out[-1].sure, w.sure))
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
        if json.loads(done.read_text()) == {"revision": REVISION, "files": FILES}:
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
        self._model = Fitted(source or str(fetch(models)), device="cpu", compute_type="int8", cpu_threads=threads or min(8, os.cpu_count() or 4))
        self._prompt, self._beam, self._fit, self._margin = prompt or None, beam, window == "fit", margin
        self._one_at_a_time = threading.Lock()

    def hear(self, sound: bytes) -> Tuple[str, List[Word]]:
        """(the sentence, its words with their times). 16 kHz, 16 bit, one channel."""
        with self._one_at_a_time:
            return self._hear(sound)

    def _hear(self, sound: bytes) -> Tuple[str, List[Word]]:
        import numpy as np
        audio = np.frombuffer(sound, dtype="int16").astype("float32") / 32768
        self._model.frames = min(3000, max(500, int(len(audio) / 160 + 100 * self._margin) // 2 * 2)) if self._fit else 3000
        parts, _ = self._model.transcribe(audio, language="en", beam_size=self._beam, temperature=0.0, word_timestamps=True, condition_on_previous_text=False,
                                          initial_prompt=self._prompt, max_new_tokens=20 + len(audio) // 2000)  # 8 pieces of words a second is more than anyone says
        words = [Word(piece, float(w.start), float(w.end), float(w.probability))
                 for p in parts for w in p.words or [] for piece in as_spoken(w.word).split()]
        words = tidy(once(words))
        return " ".join(w.text for w in words), words
