"""Gives names a way to be heard when the speech model has no pronunciation for them.

  python tools/vocabulary/sounds_like.py --words medical_words.json --model vosk-model-en-us-0.22-lgraph
      --voice en_US-arctic-medium.onnx --shard 0/6 --out part.json
  python tools/vocabulary/sounds_like.py --words medical_words.json --merge parts/ --out out/

The model knows "bankura" but not "jhargram". So a computer voice says the name,
the model writes down what it hears ("jar gram"), and that becomes a second
spelling to listen for. JARVIS still only asks "did you say Jhargram?".

Runs on GitHub, only for names not done before. The voices used here are not the
ones that the hearing test scores with (aup, gka and the American ones).
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "speech_eval"), str(HERE.parent.parent / "WakeService")]
VOICES = {"ksp": 3, "slp": 12, "axb": 14, "awb": 0, "clb": 4}
MOST = 4


def middle(text: str) -> str:
    """What was heard between "please say" and "again"."""
    got = re.search(r"\bsay (.+?) again\b", text)
    return got.group(1) if got else ""


def merge(words: Path, parts: Path, out: Path) -> None:
    """Joins the parts to the list. Everything here came from jobs that ran other
    people's code, so it is checked with JARVIS's own rules before it is written."""
    import hashlib
    sys.path.insert(0, str(HERE.parent.parent))
    from AgentCore import vocabulary
    data, sounds = json.loads(words.read_text(encoding="utf-8")), {}
    for p in sorted(parts.rglob("part-*.json")):
        sounds.update(json.loads(p.read_text(encoding="utf-8")))
    for w in data["words"]:
        if w["word"].lower() in sounds:
            w["as"] = sounds[w["word"].lower()]
    raw = (json.dumps(data, ensure_ascii=False, indent=0) + "\n").encode()
    if vocabulary.check(raw) is None or any(vocabulary.NEVER.search(w["word"]) for w in data["words"]):
        sys.exit("NOT PUBLISHED: the list does not pass JARVIS's own checks")
    old = out / "medical_words.json"
    if old.exists() and json.loads(old.read_text(encoding="utf-8"))["words"] == data["words"]:
        print("RESULT the same words as before")
        return
    old.write_bytes(raw)
    (out / "latest.json").write_text(json.dumps({"made": data["made"], "file": old.name, "bytes": len(raw),
                                                 "sha256": hashlib.sha256(raw).hexdigest()}) + "\n", encoding="utf-8")
    print(f"RESULT {len(sounds)} new, {sum(bool(w.get('as')) for w in data['words'])} names in all with a second way to be heard")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--words", required=True)
    for name in ("--model", "--voice", "--shard", "--out", "--merge"):
        ap.add_argument(name)
    args = ap.parse_args()
    if args.merge:
        return merge(Path(args.words), Path(args.merge), Path(args.out))
    from piper import PiperVoice
    from run import say
    from second_ear import EVERYDAY
    from vosk import KaldiRecognizer, Model, SetLogLevel
    SetLogLevel(-1)
    model, voice = Model(args.model), PiperVoice.load(args.voice)
    here, of = map(int, args.shard.split("/"))
    todo = sorted({w["word"].lower() for w in json.loads(Path(args.words).read_text(encoding="utf-8"))["words"]
                   if "as" not in w and any(model.vosk_model_find_word(p) < 0 for p in w["word"].lower().split())})
    todo = todo[here::of]
    ear, out = KaldiRecognizer(model, 16000), {}
    for i, name in enumerate(todo):
        heard = Counter()
        for speaker in VOICES.values():
            ear.Reset()
            ear.AcceptWaveform(say(voice, f"please say {name} again", speaker))
            text = middle(json.loads(ear.FinalResult()).get("text", ""))
            # All-everyday phrases ("give me") would be heard everywhere.
            if text and len(text) >= 4 and len(text.split()) <= 5 and not set(text.split()) <= set(EVERYDAY):
                heard[text] += 1
        out[name] = [t for t, _ in heard.most_common(MOST)]
        if i % 200 == 0:
            print(f"{i} of {len(todo)}: {name} -> {out[name]}", flush=True)
    Path(args.out).write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    print(f"RESULT {len(out)} names, {sum(bool(v) for v in out.values())} with a way to be heard")


if __name__ == "__main__":
    main()
