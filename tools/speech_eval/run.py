"""What does JARVIS hear when a doctor says a medicine or a local place?

Computer-made voices only, no recordings of people. The voices are Piper's
CMU ARCTIC set: five of its speakers are Indian English. It is still a computer
reading spelling aloud, in silence: a real ward and a real voice will be harder.

  python tools/speech_eval/run.py --voice en_US-arctic-medium.onnx --model vosk-model-en-us-0.22
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
INDIAN = {"ksp": 3, "slp": 12, "axb": 14, "aup": 15, "gka": 17}
OTHER = {"slt": 2, "bdl": 6}
#: So that ordinary speech has somewhere to go other than a medicine's name.
EVERYDAY = """a about after again all am an and any are as at back be bed before book bring but by call can check close come could
day did do does down eat eight evening every fever file find first five for forty four from get give go good had has have he her here
him his home hour how i if in is it last later list look make many me medicine message milligram minutes monday month more morning my
name need new next night nine no not note notepad now number of off old on one open or our out page patient people play please put
read ready remind report right room save say search second see send set seven she should show six sleep some start stop syrup tablet
take tell ten test than that the their them then there they thing this three time to today tomorrow turn twelve twenty two type up
us volume ward was water we week well what when where which will with work write yes yesterday you your""".split()


def say(voice, text: str, speaker: int) -> bytes:
    """16 kHz, 16-bit, one channel, with half a second of silence around it."""
    import numpy as np
    from piper import SynthesisConfig
    audio = np.concatenate([c.audio_int16_array for c in voice.synthesize(text, SynthesisConfig(speaker_id=speaker))])
    rate = voice.config.sample_rate
    at = np.arange(0, len(audio), rate / 16000)
    audio = np.interp(at, np.arange(len(audio)), audio.astype("float32"))
    quiet = np.zeros(8000, dtype="float32")
    return np.concatenate([quiet, audio, quiet]).astype("int16").tobytes()


def main() -> None:
    from piper import PiperVoice
    from vosk import KaldiRecognizer, Model, SetLogLevel
    SetLogLevel(-1)
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--second", help="a model that takes a word list: listen again for just the listed words")
    ap.add_argument("--words", help="medical_words.json")
    ap.add_argument("--out", default="heard.json")
    args = ap.parse_args()
    voice, model = PiperVoice.load(args.voice), Model(args.model)
    ear = KaldiRecognizer(model, 16000)
    listed, second = set(), None
    if args.second:
        helper = Model(args.second)
        listed = {w["word"].lower() for w in json.loads(Path(args.words).read_text(encoding="utf-8"))["words"]}
        usable = sorted(w for w in listed if all(helper.vosk_model_find_word(p) >= 0 for p in w.split()))
        print(f"SECOND knows {len(usable)} of {len(listed)} listed words")
        second = KaldiRecognizer(helper, 16000, json.dumps(usable + EVERYDAY + ["[unk]"]))
        second.SetWords(True)
    sets = json.loads((HERE / "words.json").read_text(encoding="utf-8"))
    rows = []
    for part in ("tune", "test", "ordinary"):
        for item in sets[part]:
            sentence = item if part == "ordinary" else f"type give {item} today in notepad"
            for name, speaker in {**INDIAN, **(OTHER if part != "ordinary" else {})}.items():
                sound = say(voice, sentence, speaker)
                ear.Reset()
                ear.AcceptWaveform(sound)
                heard = json.loads(ear.FinalResult()).get("text", "")
                if second:
                    second.Reset()
                    second.AcceptWaveform(sound)
                    got = json.loads(second.FinalResult()).get("result", [])
                    print(f"SECOND|{part}|{item}|{name}|" + " ".join(f"{w['word']}:{w['conf']:.2f}" for w in got))
                rows.append({"part": part, "item": item, "speaker": name, "indian": name in INDIAN, "heard": heard})
                print(f"HEARD|{part}|{item}|{name}|{heard}", flush=True)
    for part in ("tune", "test"):
        for indian in (True, False):
            r = [x for x in rows if x["part"] == part and x["indian"] == indian]
            ok = sum(bool(re.search(rf"\b{re.escape(x['item'].lower())}\b", x["heard"])) for x in r)
            print(f"RESULT {part} {'indian' if indian else 'other':6} heard_right={ok}/{len(r)}")
    for part in ("tune", "test"):
        for item in sets[part]:
            print(f"KNOWN|{part}|{item}|{all(model.vosk_model_find_word(w.lower()) >= 0 for w in item.split())}")
    Path(args.out).write_text(json.dumps(rows, ensure_ascii=False, indent=0), encoding="utf-8")


if __name__ == "__main__":
    main()
