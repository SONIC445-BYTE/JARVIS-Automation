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
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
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


def vosk_plain(args, listed):
    from vosk import KaldiRecognizer, Model
    ear = KaldiRecognizer(Model(args.model), 16000)
    ear.SetWords(True)

    def hear(sound: bytes) -> tuple[str, list[str]]:
        ear.Reset()
        ear.AcceptWaveform(sound)
        return json.loads(ear.FinalResult()).get("text", ""), []
    return hear


def vosk_twice(args, listed):
    """First the sentence, then again with only the listed words to choose from,
    asking for the ten best answers, not one."""
    from vosk import KaldiRecognizer, Model
    model = Model(args.model)
    first = KaldiRecognizer(model, 16000)
    usable = sorted(w for w in listed if all(model.vosk_model_find_word(p) >= 0 for p in w.split()))
    print(f"SECOND knows {len(usable)} of {len(listed)} listed words")
    second = KaldiRecognizer(model, 16000, json.dumps(usable + EVERYDAY + ["[unk]"]))
    second.SetMaxAlternatives(10)

    def hear(sound: bytes) -> tuple[str, list[str]]:
        for ear in (first, second):
            ear.Reset()
            ear.AcceptWaveform(sound)
        text = json.loads(first.FinalResult()).get("text", "")
        return text, [a["text"] for a in json.loads(second.FinalResult()).get("alternatives", [])]
    return hear


def sherpa(args, listed):
    """A newer offline model (a transducer). `--boost` leans it towards the listed words."""
    import numpy as np
    import sherpa_onnx
    d = Path(args.model)
    part = lambda name: str(sorted(d.glob(f"{name}*.onnx"), key=lambda p: "int8" not in p.name)[0])  # noqa: E731
    nemo, extra = "nemo" in d.name, {}
    if args.boost:
        # The model's own word pieces in rank order, in the form the library reads.
        rows = [t.rsplit(" ", 1)[0] for t in (d / "tokens.txt").read_text(encoding="utf-8").splitlines()]
        Path("bpe.vocab").write_text("".join(f"{t}\t{-n}\n" for n, t in enumerate(rows)), encoding="utf-8")
        case = str.upper if any(t.isupper() and len(t) > 2 for t in rows) and not nemo else str
        Path("hot.txt").write_text("".join(case(w) + "\n" for w in sorted(listed)), encoding="utf-8")
        extra = {"hotwords_file": "hot.txt", "hotwords_score": args.boost, "modeling_unit": "bpe", "bpe_vocab": "bpe.vocab"}
    ear = sherpa_onnx.OfflineRecognizer.from_transducer(
        encoder=part("encoder"), decoder=part("decoder"), joiner=part("joiner"), tokens=str(d / "tokens.txt"), num_threads=4,
        model_type="nemo_transducer" if nemo else "", decoding_method="modified_beam_search" if args.boost else "greedy_search",
        max_active_paths=8, **extra)

    def hear(sound: bytes) -> tuple[str, list[str]]:
        stream = ear.create_stream()
        stream.accept_waveform(16000, np.frombuffer(sound, dtype="int16").astype("float32") / 32768)
        ear.decode_stream(stream)
        return re.sub(r"[^\w' ]", " ", stream.result.text.lower()), []
    return hear


class VoskFirst:
    """JARVIS's first ear as it is today."""

    def __init__(self, args):
        from second_ear import Timed
        from vosk import KaldiRecognizer, Model
        self.ear = KaldiRecognizer(Model(args.model), 16000)
        self.ear.SetWords(True)
        self.timed = Timed(self.ear)

    def __call__(self, sound: bytes):
        self.timed.begin()
        self.timed.accept(b"\0" * 32000)  # a second of silence only the first ear hears
        self.ear.FinalResult()
        self.timed.begin()
        self.timed.accept(sound)
        answer = json.loads(self.ear.FinalResult())
        return answer.get("text", ""), self.timed.words(answer)


class WhisperFirst:
    """OpenAI's Whisper (MIT licence) run by faster-whisper on the processor, offline.
    Its words are written the way JARVIS reads them: small letters, no full stops."""

    def __init__(self, args):
        from faster_whisper import WhisperModel
        self.ear, self.prompt, self.beam = WhisperModel(args.first.split(":", 1)[1], device="cpu", compute_type="int8", cpu_threads=args.threads), args.prompt or None, args.beam

    def __call__(self, sound: bytes):
        import numpy as np
        from second_ear import Word
        parts, _ = self.ear.transcribe(np.frombuffer(sound, dtype="int16").astype("float32") / 32768, language="en", beam_size=self.beam, temperature=0.0,
                                       word_timestamps=True, condition_on_previous_text=False, initial_prompt=self.prompt)
        words = []
        for w in (w for p in parts for w in p.words or []):
            for piece in re.sub(r"[^\w'. ]", " ", w.word.lower()).split():
                piece = re.sub(r"(?<!\d)\.|\.(?!\d)", "", piece)
                if piece:
                    words.append(Word(piece, float(w.start), float(w.end), float(w.probability)))  # numpy numbers can't be written as JSON
        return " ".join(w.text for w in words), words


def jarvis(args) -> None:
    """JARVIS's own two ears and its own rule for asking, one JSON line a sentence.
    With --first whisper:<size> the first ear is Whisper instead."""
    import resource
    import time

    from piper import PiperVoice
    sys.path.insert(0, str(HERE.parent.parent / "WakeService"))
    from second_ear import SecondEar  # the file itself: the package wants Windows parts
    memory = lambda: resource.getrusage(resource.RUSAGE_SELF).ru_maxrss // 1024  # noqa: E731
    start = time.time()
    first = WhisperFirst(args) if args.first.startswith("whisper:") else VoskFirst(args)
    print(f"RESULT first ear {args.first} ready in {time.time() - start:.0f} s, memory {memory()} MB")
    start = time.time()
    second = SecondEar(Path(args.second).parent)
    print(f"RESULT second ear listens for {len(second.listed)} names, knows {second.knows}, ready in {time.time() - start:.0f} s, memory {memory()} MB")
    voice = PiperVoice.load(args.voice)
    sets = json.loads((HERE / "words.json").read_text(encoding="utf-8"))
    firsts, seconds, spoken = [], [], 0.0
    for part in args.parts.split(","):
        for item in sets[part]:
            sentence = f"type give {item} today in notepad" if part in ("tune", "test") else item
            for name, speaker in {**INDIAN, **OTHER}.items():
                sound = say(voice, sentence, speaker)
                t = time.time()
                text, words = first(sound)
                t, before = time.time(), t
                d = second.doubt(words, sound)
                firsts, seconds, spoken = firsts + [t - before], seconds + [time.time() - t], spoken + len(sound) / 32000
                print("TRACE|" + json.dumps({"part": part, "item": item, "voice": name, "heard": text, "doubt": d and {
                    "before": d.before, "said": d.said, "after": d.after, "options": d.options, "sure": d.sure, "more": d.more}}, ensure_ascii=False), flush=True)
    slow = lambda x: sorted(x)[int(len(x) * 0.9)]  # noqa: E731
    print(f"RESULT {len(firsts)} sentences of {spoken / len(firsts):.1f} s. First ear: {sum(firsts) / len(firsts):.2f} s each, slowest tenth over {slow(firsts):.2f} s. "
          f"Second ear: {sum(seconds) / len(seconds):.2f} s each, slowest tenth over {slow(seconds):.2f} s. Memory {memory()} MB")


def has(item: str, text: str) -> bool:
    return re.search(rf"\b{re.escape(item.lower())}\b", " ".join(text.split())) is not None


def main() -> None:
    import time

    from piper import PiperVoice
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", required=True)
    ap.add_argument("--model")
    ap.add_argument("--first", default="vosk", help="vosk, or whisper:<size>, with --engine jarvis")
    ap.add_argument("--prompt", default="")
    ap.add_argument("--beam", type=int, default=5)
    ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--engine", choices=("vosk_plain", "vosk_twice", "sherpa", "jarvis"), required=True)
    ap.add_argument("--second")
    ap.add_argument("--parts", default="tune,test,ordinary,ordinary_test,notes,answers")
    ap.add_argument("--words", help="medical_words.json")
    ap.add_argument("--more-words", help="local_words.txt")
    ap.add_argument("--boost", type=float, default=0)
    args = ap.parse_args()
    if args.engine == "jarvis":
        return jarvis(args)
    listed = {w["word"].lower(): w["kind"] for w in json.loads(Path(args.words).read_text(encoding="utf-8"))["words"]}
    for line in Path(args.more_words).read_text(encoding="utf-8").splitlines() if args.more_words else []:
        if line and line[0] not in "#[":
            listed[line.strip().lower()] = "local"
    voice, start = PiperVoice.load(args.voice), time.time()
    hear = globals()[args.engine](args, listed)
    print(f"RESULT loading took {time.time() - start:.0f} s with {len(listed)} words")
    names = [w for w in listed if len(w) > 3]
    sets = json.loads((HERE / "words.json").read_text(encoding="utf-8"))
    rows, took, spoken = [], 0.0, 0.0
    for part in ("tune", "test", "ordinary"):
        for item in sets[part]:
            sentence = item if part == "ordinary" else f"type give {item} today in notepad"
            for name, speaker in {**INDIAN, **(OTHER if part != "ordinary" else {})}.items():
                sound = say(voice, sentence, speaker)
                start = time.time()
                text, more = hear(sound)
                took, spoken = took + time.time() - start, spoken + len(sound) / 32000
                rows.append({"part": part, "item": item, "indian": name in INDIAN, "text": text, "more": more})
                print(f"HEARD|{part}|{item}|{name}|{text}|{' / '.join(more)}", flush=True)
    print(f"RESULT {took / spoken:.2f} s of work for each second of speech")
    for part in ("tune", "test"):
        for indian in (True, False):
            r = [x for x in rows if x["part"] == part and x["indian"] == indian]
            line = f"RESULT {part} {'indian' if indian else 'other':6} n={len(r)} first={sum(has(x['item'], x['text']) for x in r)}"
            if r[0]["more"]:
                line += f" best_guess={sum(has(x['item'], x['more'][0]) for x in r)} in_ten={sum(any(has(x['item'], m) for m in x['more']) for x in r)}"
            wrong = [x for x in r if any(listed[w] == "medicine" and w != x["item"].lower() and has(w, (x["more"] or [x["text"]])[0]) for w in names)]
            print(line + f" another_medicine={len(wrong)}")
    r = [x for x in rows if x["part"] == "ordinary"]
    said = lambda w, x: has(w, x["item"])  # noqa: E731
    print(f"RESULT ordinary n={len(r)} exact={sum(' '.join(x['text'].split()) == x['item'].lower() for x in r)} "
          f"medicine_nobody_said={sum(any(listed[w] == 'medicine' and has(w, (x['more'] or [x['text']])[0]) and not said(w, x) for w in names) for x in r)}")


if __name__ == "__main__":
    main()
