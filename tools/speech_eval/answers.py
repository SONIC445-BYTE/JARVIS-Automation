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

YES = ("yes yeah yep yup ok okay sure correct right|go ahead|do it|yes please|yes do it|please do|yes go ahead|ok do it|okay go ahead|yes yes")
NO = ("no nope none cancel stop wait never|no thanks|not now|do not|don't|never mind|none of these|none of them|neither|go back")
NUMBER = ("one two three first second third|number one|number two|number three|the first one|the second one|the third one|the first|the second|the third")
#: Everyday words, so that other speech has somewhere to go than a yes.
OTHERS = ("""a about after again all am an and any are as at back be bed but by call can chest come could day did do does down dress for from get give good
guess has have he hello her here him his how i if in is it just know last less let look make me more morning my next night not now nurse of off on open or our
out outside patient please room said say says second see she should so some stable success test that the their them then there they this time to today up us was
we well what when where which who will with yesterday yet you your""")


def flat(groups: str) -> list:
    return [w for part in groups.split("|") for w in ([part] if groups.split("|").index(part) else part.split())]


def main(voice_file: str, models: str) -> None:
    from piper import PiperVoice
    from vosk import KaldiRecognizer, Model
    voice = PiperVoice.load(voice_file)
    sets = json.loads((HERE / "words.json").read_text(encoding="utf-8"))
    means = {**{w: "yes" for w in flat(YES)}, **{w: "no" for w in flat(NO)}}
    numbers = {"one": 1, "first": 1, "two": 2, "second": 2, "three": 3, "third": 3}

    def meaning(text: str) -> str:
        text = " ".join(w for w in text.replace("[unk]", "").split())
        if text in means:
            return means[text]
        left = [w for w in text.split() if w not in ("the", "number", "one") or text == "one" or text == "number one"]
        left = [w for w in left if w != "number"]
        return str(numbers[left[0]]) if len(left) == 1 and left[0] in numbers else "other"
    want = {**{t: "yes" for t in sets["answers_yes"]}, **{t: "no" for t in sets["answers_no"]}, **{t: str(1 + n % 3) for n, t in enumerate(sets["answers_number"])}, **{t: "other" for t in sets["not_yes"]}}
    sounds = [(t, name, say(voice, t, who)) for t in want for name, who in {**INDIAN, **OTHER}.items()]
    only = json.dumps(flat(YES) + flat(NO) + flat(NUMBER) + ["[unk]"])
    wide = json.dumps(sorted(set(flat(YES) + flat(NO) + flat(NUMBER) + OTHERS.split())) + ["[unk]"])
    for name in ("vosk-model-en-us-0.22-lgraph", "vosk-model-small-en-us-0.15"):
        start = time.time()
        model = Model(f"{models}/{name}")
        print(f"RESULT {name} loaded in {time.time() - start:.1f} s")
        for how, grammar in (("free", None), ("answers only", only), ("answers and everyday words", wide)):
            ear = KaldiRecognizer(model, 16000, *([grammar] if grammar else []))
            ear.SetWords(True)
            rows, t = [], time.time()
            for text, who, sound in sounds:
                ear.Reset()
                ear.AcceptWaveform(sound)
                got = json.loads(ear.FinalResult())
                sure = min([w["conf"] for w in got.get("result", [])] or [0])
                rows.append((text, who, got.get("text", ""), sure))
                print(f"ANSWER|{name}|{how}|{text}|{who}|{got.get('text', '')}|{sure:.2f}")
            took = (time.time() - t) / len(rows)
            for least in (0.0, 0.7, 0.9):
                said = [(want[r[0]], meaning(r[2]) if r[3] >= least else "other", r) for r in rows]
                line = " ".join(f"{k}={sum(w == g for w, g, _ in said if w in kinds)}/{sum(w in kinds for w, g, _ in said)}" for k, kinds in
                                (("yes", ("yes",)), ("no", ("no",)), ("number", ("1", "2", "3"))))
                wrong = [r for w, g, r in said if g == "yes" and w != "yes"]
                mixed = [r for w, g, r in said if {w, g} == {"yes", "no"}]
                other = [r for w, g, r in said if w in "123" and g in "123" and w != g]
                print(f"RESULT {name} | {how} | sure>={least} | {line} | wrong yes={len(wrong)}/{sum(w != 'yes' for w, _, _ in said)} yes-no swapped={len(mixed)} wrong number={len(other)} | "
                      f"{took:.2f} s each | {sorted({(r[0], r[2]) for r in wrong})[:8]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
