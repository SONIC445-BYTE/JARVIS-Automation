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
REVISION = "main"
FILES = {"config.json": "", "tokenizer.json": "", "vocabulary.txt": "", "model.bin": ""}
SIZE = "484 MB"


def as_spoken(text: str) -> str:
    """Whisper writes "Open Notepad, please." and "6:30 p.m."; JARVIS reads small
    letters without full stops, as its orders were written for: "open notepad please"."""
    text = text.lower().replace("\u2019", "'").replace("%", " percent ")
    text = re.sub(r"\b([ap])\.\s?m\b\.?", r"\1m", text)
    text = re.sub(r"[^\w'.:/ ]", " ", text)
    text = re.sub(r"(?<!\d)[.:/]|[.:/](?!\d)", " ", text)  # only inside numbers: 2.5, 6:30, 120/80
    return " ".join(text.split())


def _good(path: Path, sha: str) -> bool:
    if not path.exists():
        return False
    if not sha:
        return True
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
        if _good(home / name, sha) and sha:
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
    def __init__(self, models: Path, threads: int = 0, source: str = ""):
        from faster_whisper import WhisperModel
        self._model = WhisperModel(source or str(fetch(models)), device="cpu", compute_type="int8", cpu_threads=threads or min(8, os.cpu_count() or 4))

    def hear(self, sound: bytes) -> Tuple[str, List[Word]]:
        """(the sentence, its words with their times). 16 kHz, 16 bit, one channel."""
        import numpy as np
        audio = np.frombuffer(sound, dtype="int16").astype("float32") / 32768
        parts, _ = self._model.transcribe(audio, language="en", beam_size=5, temperature=0.0, word_timestamps=True, condition_on_previous_text=False)
        words = [Word(piece, float(w.start), float(w.end), float(w.probability))
                 for p in parts for w in p.words or [] for piece in as_spoken(w.word).split()]
        return " ".join(w.text for w in words), words
