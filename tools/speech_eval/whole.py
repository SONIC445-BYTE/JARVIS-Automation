"""JARVIS's ears as a whole: the sound comes in at the speed of speech, as from a
microphone, through LocalSTT.listen_once, with all three ears loaded.

run.py gives each ear a finished recording, so it can't see what goes wrong between them:
a sentence cut after a loud noise, a soft ending lost, a decimal point dropped, or a wait
that is too long (review of 61bab84d). Computer voices, invented sentences.

  python tools/speech_eval/whole.py models/en_US-arctic-medium.onnx models              doses, three voices, five ways
  python tools/speech_eval/whole.py models/en_US-arctic-medium.onnx models numbers      seven voices, a quiet room
"""
from __future__ import annotations

import json
import re
import sys
import threading
import time
import types
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent), str(HERE)]
from run import INDIAN, OTHER, say  # noqa: E402

VOICES = {**{k: INDIAN[k] for k in ("ksp", "aup")}, "slt": OTHER["slt"]}
now = {"sound": None, "ended": 0.0}


class InputStream:
    """The microphone: a fifth of a second at a time, then a quiet room."""

    def __init__(self, callback, blocksize=3200, **k):
        self.callback, self.size, self.on = callback, blocksize, True

    def __enter__(self):
        self.t = threading.Thread(target=self.play, daemon=True)
        self.t.start()
        return self

    def play(self):
        import numpy as np
        sound, begun = now["sound"], time.time()
        now["ended"] = begun + len(sound) / 16000
        room = np.random.default_rng(1)
        sound = np.concatenate([sound, np.zeros(16000 * 6, dtype="float32")])
        sound = (sound + room.normal(0, 0.0008, len(sound))).astype("float32")
        for i in range(0, len(sound), self.size):
            if not self.on:
                return
            piece = sound[i:i + self.size]
            time.sleep(max(0, begun + (i + self.size) / 16000 - time.time()))
            self.callback(piece.reshape(-1, 1), len(piece), None, None)

    def __exit__(self, *a):
        self.on = False
        self.t.join(2)


def ways(sound):
    """The same sentence, said in a quiet room and in worse ways."""
    import numpy as np
    voice = np.frombuffer(sound, dtype="int16").astype("float32")
    voice *= 0.15 / np.abs(voice).max()
    middle = len(voice) // 2
    # The quietest tenth of a second near the middle: between two words, if there is one.
    at = min(range(middle - 8000, middle + 8000, 400), key=lambda i: float(np.abs(voice[i:i + 1600]).sum())) + 800
    bang = np.random.default_rng(2).uniform(-0.9, 0.9, 3200).astype("float32")
    slam = voice.copy()
    slam[8000 - 3200:8000] += bang  # just before the first word
    return {"plain": voice, "a slam before it": slam, "a slam between two words": np.concatenate([voice[:at], bang, voice[at:]]),
            "softer after the middle": np.concatenate([voice[:at], 0.17 * voice[at:]]), "a short pause": np.concatenate([voice[:at], np.zeros(6400, dtype="float32"), voice[at:]])}


def plain(text: str) -> str:
    from AgentCore.skills.spoken import normalize
    text = re.sub(r"\bmilligrams?\b", "mg", re.sub(r"\bmillilit(?:re|er)s?\b", "ml", text or ""))
    text = re.sub(r"(\d+) over (\d+)", r"\1/\2", normalize(text))
    return " ".join(re.sub(r"[^\w./ ]", " ", text).split())


def main(voice_file: str, models: str, part: str = "doses") -> None:
    from piper import PiperVoice
    sys.modules["sounddevice"] = types.SimpleNamespace(InputStream=InputStream)
    from WakeService.digits import agree
    from WakeService.local_stt import LocalSTT
    LocalSTT.MODEL_DIR = Path(models)
    ears, begun = LocalSTT(), time.time()
    while (ears._whisper is None or ears._second is None) and time.time() - begun < 900:
        time.sleep(0.2)
    print(f"RESULT ears ready after {time.time() - begun:.0f} s: Whisper {ears._whisper is not None}, second ear {ears._second is not None}")
    voice = PiperVoice.load(voice_file)
    items = json.loads((HERE / "words.json").read_text(encoding="utf-8"))[part]
    voices, only = (VOICES, None) if part == "doses" else ({**INDIAN, **OTHER}, "plain")
    rows = []
    for item in items:
        for name, speaker in voices.items():
            for way, sound in ways(say(voice, item["said"], speaker)).items():
                if only and way != only:
                    continue
                now["sound"] = sound
                text = ears.listen_once(8.0) or ""
                took, doubt, quick = time.time() - now["ended"], ears.take_doubt(), ears.take_numbers()
                want, got = plain(item["means"]), plain(text)
                numbers = lambda t: re.findall(r"\d[\d./:]*", t)  # noqa: E731
                row = {"way": way, "exact": got == want, "numbers": numbers(got) == numbers(want), "end": got.split()[-2:] == want.split()[-2:], "asks": doubt is not None, "took": took,
                       "asks_number": quick is not None and not agree(text.split(), quick) and text.startswith(("type", "note", "calculate", "remind"))}  # not for plain orders
                rows.append(row)
                print("WHOLE|" + json.dumps({**row, "took": round(took, 2), "voice": name, "want": want, "got": got, "options": doubt and doubt.options, **ears.last_heard}), flush=True)
    for way in dict.fromkeys(r["way"] for r in rows):
        r = [x for x in rows if x["way"] == way]
        waits = sorted(x["took"] for x in r)
        print(f"RESULT {way:26} n={len(r)} exact={sum(x['exact'] for x in r)} numbers_right={sum(x['numbers'] for x in r)} last_two_words_right={sum(x['end'] for x in r)} asks={sum(x['asks'] for x in r)} "
              f"wrong_number_not_asked={sum(not x['numbers'] and not x['asks_number'] for x in r)} needless_number_question={sum(x['numbers'] and x['asks_number'] for x in r)} "
              f"wait: middle {waits[len(waits) // 2]:.1f} s, longest {waits[-1]:.1f} s")


if __name__ == "__main__":
    main(*sys.argv[1:4])
