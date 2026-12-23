"""How safely can a small ear hear a yes, a no or a number after JARVIS asks?

Compares ways of listening on the same computer voices. A wrong "yes" starts an
action, so that is counted by itself. Run by .github/workflows/speech-eval.yml.
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent.parent)]
from run import INDIAN, OTHER, say  # noqa: E402
sys.path.insert(0, str(HERE.parent.parent / "WakeService"))
import answers as ears  # noqa: E402  (the file itself: the package wants Windows parts)

def main(voice_file: str, models: str) -> None:
    from piper import PiperVoice
    from vosk import KaldiRecognizer, Model
    voice = PiperVoice.load(voice_file)
    sets = json.loads((HERE / "words.json").read_text(encoding="utf-8"))
    numbers = {"one": "1", "first": "1", "two": "2", "second": "2", "three": "3", "third": "3"}

    def meaning(text: str) -> str:
        kind = ears.meaning(text)
        return next(n for w, n in numbers.items() if w in text.removesuffix(" one").split() or text == w) if kind == "which" else kind or "other"
    want = {**{t: "yes" for t in sets["answers_yes"]}, **{t: "no" for t in sets["answers_no"]}, **{t: str(1 + n % 3) for n, t in enumerate(sets["answers_number"])}, **{t: "other" for t in sets["not_yes"]}}
    sounds = [(t, name, say(voice, t, who)) for t in want for name, who in {**INDIAN, **OTHER}.items()]
    for name in ("vosk-model-en-us-0.22-lgraph", "vosk-model-small-en-us-0.15"):
        model = Model(f"{models}/{name}")
        free = KaldiRecognizer(model, 16000)
        hear = ears.listener(model)
        rows, t = [], time.time()
        for text, who, sound in sounds:
            free.Reset()
            free.AcceptWaveform(sound)
            wrote = json.loads(free.FinalResult()).get("text", "")
            got = hear(sound, wrote)
            rows.append((text, who, got, wrote))
            print(f"ANSWER|{name}|{text}|{who}|{got}|{wrote}")
        said = [(want[r[0]], meaning(r[2]), r) for r in rows]
        line = " ".join(f"{k}={sum(w == g for w, g, _ in said if w in kinds)}/{sum(w in kinds for w, _, _ in said)}" for k, kinds in (("yes", ("yes",)), ("no", ("no",)), ("number", ("1", "2", "3"))))
        for what, bad in (("wrong yes", [r for w, g, r in said if g == "yes" and w != "yes"]), ("wrong no", [r for w, g, r in said if g == "no" and w != "no"]),
                          ("wrong number", [r for w, g, r in said if g in "123" and w != g])):
            line += f" | {what}={len(bad)}/{len(said)} {sorted({(r[0], r[2]) for r in bad})[:8]}"
        print(f"RESULT {name} | {line} | {(time.time() - t) / len(rows):.2f} s each | missed {sorted({(r[0], r[3]) for w, g, r in said if w != 'other' and g != w})[:12]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
