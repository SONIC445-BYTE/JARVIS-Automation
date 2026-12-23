"""Which voice should JARVIS speak with? Measured on the PC, not taken from a web page
(blueprint, "Qwen3-TTS evaluation": measure before replacing the voice).

  python tools/voice_out/measure.py <folder with the Kokoro files> <folder for samples>

For each voice: how long until it can start to speak, how much computing one second of
speech takes, how much memory, and what another program (Whisper) understands of it, as a
rough sign of how clear it is. Whether it sounds natural only a person can say: listen to
the samples. Invented sentences.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

SAY = ["Okay.", "Notepad is open.", "Step 1 of 2: open notepad. Go ahead? Say yes or no.",
       "Let me check the numbers. Did you say: type paracetamol 650 mg twice a day? Say yes or no.",
       "Bed 4 is waiting for the summary, doctor, for 40 minutes, and the medicines, pharmacy, for 40 minutes.",
       "Token 12, please come in.", "I'm not sure of one word. Did you say ceftriaxone, or cefuroxime?",
       "The reminder is set for 3:30 PM: check potassium for bed 7.", "I couldn't save that, so nothing has changed.",
       "Pulse 84, blood pressure 130 over 90, temperature 98.6.", "Did you say pantoprazole 40 mg before food?",
       "The next patient is Asha Das, forty five years, fever for three days.", "Telmisartan 40 mg once a day, and metformin 500 mg twice a day.",
       "All 3 steps are done, and each one was checked.", "Jhargram: 24 degrees, light rain."]
_SAPI = """
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SetOutputToWaveFile($env:J_WAV)
$s.Speak($env:J_SAY)
$s.Dispose()
"""
_ONECORE = """
$null = [Windows.Media.SpeechSynthesis.SpeechSynthesizer, Windows.Media.SpeechSynthesis, ContentType=WindowsRuntime]
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$as = ([System.WindowsRuntimeSystemExtensions].GetMethods() | ? { $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' })[0]
$s = New-Object Windows.Media.SpeechSynthesis.SpeechSynthesizer
[Windows.Media.SpeechSynthesis.SpeechSynthesizer]::AllVoices | % { Write-Output ("VOICE " + $_.DisplayName + " " + $_.Language) }
$t = $as.MakeGenericMethod([Windows.Media.SpeechSynthesis.SpeechSynthesisStream]).Invoke($null, @($s.SynthesizeTextToStreamAsync($env:J_SAY)))
$t.Wait()
$in = [System.IO.WindowsRuntimeStreamExtensions]::AsStreamForRead($t.Result)
$out = [System.IO.File]::Create($env:J_WAV); $in.CopyTo($out); $out.Close()
"""


def powershell(script):
    def speak(text, wav):
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], env={**os.environ, "J_SAY": text, "J_WAV": str(wav)}, capture_output=True, text=True, timeout=120)
        if not wav.exists():
            raise RuntimeError((r.stderr or r.stdout)[:400])
        return r.stdout
    return speak


def kokoro(folder: Path, model: str, voice: str):
    import soundfile as sf
    from kokoro_onnx import Kokoro
    k = Kokoro(str(folder / model), str(folder / "voices-v1.0.bin"))

    def speak(text, wav):
        sound, rate = k.create(text, voice=voice, speed=1.0, lang="en-gb" if voice[0] == "b" else "en-us")
        sf.write(str(wav), sound, rate)
    return speak


def words(text):
    from AgentCore.skills.spoken import normalize
    text = re.sub(r"(\d+) over (\d+)", r"\1/\2", normalize(text.lower()))
    return re.sub(r"[^\w./: ]", " ", re.sub(r"(?<!\d)[.:]|[.:](?!\d)", " ", text)).split()


def main(models: str, samples: str) -> None:
    import difflib

    import numpy as np
    import psutil
    import soundfile as sf
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    out = Path(samples)
    out.mkdir(parents=True, exist_ok=True)
    folder, me = Path(models), psutil.Process()
    voices = {"windows now (SAPI)": lambda: powershell(_SAPI), "windows newer (OneCore)": lambda: powershell(_ONECORE)}
    for model in ("kokoro-v1.0.int8.onnx", "kokoro-v1.0.fp16.onnx", "kokoro-v1.0.onnx"):
        if (folder / model).exists():
            for v in ("af_heart", "bf_emma") if model == "kokoro-v1.0.onnx" else ("af_heart",):
                voices[f"{model[:-5]} {v}"] = lambda model=model, v=v: kokoro(folder, model, v)
    made = {}
    print(f"RESULT {os.cpu_count()} processors, {sys.platform}")
    for name, make in voices.items():
        try:
            before, begun = me.memory_info().rss, time.perf_counter()
            speak = make()
            ready, waits, seconds, told = time.perf_counter() - begun, [], [], ""
            for i, text in enumerate(SAY):
                wav = out / (re.sub(r"\W+", "_", name) + f"_{i:02}.wav")
                t = time.perf_counter()
                told = speak(text, wav) or told
                waits.append(time.perf_counter() - t)
                seconds.append(sf.info(str(wav)).duration)
                made.setdefault(name, []).append(wav)
            short = sorted(w for w, text in zip(waits, SAY) if len(text) < 40)
            print(f"RESULT {name:34} ready after {ready:4.1f} s | until it speaks: short answer {short[len(short) // 2]:.2f} s, middle {sorted(waits)[len(waits) // 2]:.2f} s, longest {max(waits):.2f} s | "
                  f"{sum(waits) / sum(seconds):.2f} s of computing per second of speech | {(me.memory_info().rss - before) / 1e6:.0f} MB more", flush=True)
            for line in set(l for l in told.splitlines() if l.startswith("VOICE")):
                print("RESULT   ", line)
        except Exception as e:
            print(f"RESULT {name:34} doesn't work here: {type(e).__name__}: {str(e)[:300]}", flush=True)
    from faster_whisper import WhisperModel
    try:
        ear = WhisperModel("small.en", device="cpu", compute_type="int8")
    except ValueError:
        ear = WhisperModel("small.en", device="cpu", compute_type="default")

    def listen(wav):
        sound, rate = sf.read(str(wav), dtype="float32", always_2d=True)
        sound = sound.mean(axis=1)
        return np.interp(np.arange(0, len(sound), rate / 16000), np.arange(len(sound)), sound).astype("float32")
    for name, wavs in made.items():
        right = total = 0
        wrong = []
        for text, wav in zip(SAY, wavs):
            heard = " ".join(s.text for s in ear.transcribe(listen(wav), language="en", beam_size=5)[0])
            a, b = words(text), words(heard)
            same = sum(m.size for m in difflib.SequenceMatcher(None, a, b).get_matching_blocks())
            right, total = right + same, total + len(a)
            if a != b:
                wrong.append([" ".join(a), " ".join(b)])
        print(f"RESULT {name:34} understood: {right} of {total} words")
        for w in wrong:
            print("   ", json.dumps(w))


if __name__ == "__main__":
    main(*sys.argv[1:3])
