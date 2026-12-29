"""How well JARVIS hears "stop" while it speaks, measured with the voices of Windows.

  python tools/stop_check.py

Three questions: is "stop" heard, also over JARVIS's own voice from the loudspeaker; how
fast; and does JARVIS's own voice, or talk in the room, stop it by mistake? Computer
voices in silence, no real room: a real ward will be harder.
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

STOPS = ["stop", "jarvis stop", "stop jarvis", "stop it", "stop stop stop", "please stop", "jarvis, please stop now", "stop that"]
JARVIS = """Yes?|Okay.|Going to sleep.|Step one: Notepad is open.|Step two of three: type the note. Go ahead? Say yes or no.|All three steps are done, and each one was checked.
I couldn't find that chat in WhatsApp Web. Nothing was sent.|The volume is at forty percent now.|I will remind you at five thirty to call the laboratory.
Bed four, potassium six point one, seen at nine this morning. The repeat sample is still missing.|The discharge summary for bed seven is waiting for the pharmacy.
It is twenty four degrees in Jhargram, with light rain in the evening.|I opened the browser and searched for the dengue guideline.
Your message is typed but not sent. Check that the chat is with the right person, then press Send yourself.|I don't have a skill for that.
The top three patients on your list are Gita, Rahul and Anil.|The shop opens at ten.|I dropped the second reminder, as you asked.|Start with the first step, then go on to the next.
Pneumonia is an infection of the lungs. It is most often caused by bacteria or viruses, and it can be mild or severe.|Notepad already has text in it, so I put the note at the end.
Calculator shows one hundred and twenty.|I couldn't see for certain that it worked. Please have a look.|What would you like me to do next?|Good morning, doctor. You have six patients today.
The appointment with Mister Das is at half past eleven.|I opened Spotify and pressed play.|Shall I close the window? There may be something you have not saved.
Photosynthesis is how plants make sugar from light, water and carbon dioxide.|Turn the brightness up to eighty percent? Say yes or no.|This part of me is switched off.""".replace("\n", "|").split("|")
ROOM = """Can you check the drip in bed six?|The patient in the corner is asking for water.|Please start the oxygen at two litres.|Call the house surgeon.|Where is the blood report?
He has had a drop in pressure since the morning.|Give him the top sheet from that file.|We are out of gloves.|I will be back in ten minutes.|The ambulance is at the gate.
Did you eat lunch?|The bus was late again today.|Put it on the table over there.|She is sleeping now.|Let us do the round at four.|Close the door behind you.""".replace("\n", "|").split("|")
WARD_STOP = ["stop the infusion", "we should not stop the insulin", "the bleeding did not stop", "don't stop now", "the bus stop is near the gate"]

_MAKE = r"""
Add-Type -AssemblyName System.Speech
$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono')
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$n = 0
foreach ($v in $s.GetInstalledVoices()) { if ($v.VoiceInfo.Culture.Name -like 'en*') { "VOICE|" + $v.VoiceInfo.Name } }
foreach ($j in (Get-Content -Raw -Encoding UTF8 $args[0] | ConvertFrom-Json)) {
  $s.SelectVoice($j.voice); $s.Rate = $j.rate
  $s.SetOutputToWaveFile($j.to, $f); $s.Speak($j.text); $s.SetOutputToNull()
}
"""


def make(jobs):
    """[(text, voice, rate)] -> sounds, 16 kHz, as loud as one another."""
    folder = Path(tempfile.mkdtemp())
    (folder / "make.ps1").write_text(_MAKE, encoding="utf-8")

    def go(rows):
        (folder / "jobs.json").write_text(json.dumps(rows), encoding="utf-8")
        return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(folder / "make.ps1"), str(folder / "jobs.json")],
                              capture_output=True, text=True, check=True).stdout
    if jobs is None:
        return [x.split("|")[1].strip() for x in go([]).splitlines() if x.startswith("VOICE|")]
    go([{"text": t, "voice": v, "rate": r, "to": str(folder / f"{i}.wav")} for i, (t, v, r) in enumerate(jobs)])
    out = []
    for i in range(len(jobs)):
        with wave.open(str(folder / f"{i}.wav")) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768
        loud = np.nonzero(np.abs(x) > 0.01)[0]
        x = x[loud[0]:loud[-1] + 1]
        out.append(x * 0.1 / max(1e-6, float(np.sqrt(np.mean(x ** 2)))))
    return out


def main() -> None:
    from vosk import KaldiRecognizer

    from WakeService.stop_ear import CAREFUL, GRAMMAR, OVER_VOICE, PIECE, QUIET, RATE, Listener, mode_for
    from WakeService.wake_detector import WakeDetector
    model = WakeDetector()._model
    voices = make(None)
    print("voices:", voices)
    quiet = np.zeros(RATE // 2, dtype=np.float32)

    def when(sound, mode=QUIET) -> float:
        """Seconds until "stop" is heard, or -1."""
        ear = Listener(KaldiRecognizer(model, RATE, GRAMMAR))
        sound = (np.clip(np.concatenate([quiet, sound, quiet, quiet]), -1, 1) * 32767).astype(np.int16)
        for at in range(0, len(sound) - PIECE, PIECE):
            if ear.hears_stop(sound[at:at + PIECE].tobytes(), mode):
                return (at + PIECE) / RATE - 0.5
        return -1.0

    own = dict(zip(JARVIS, make([(t, voices[0], 0) for t in JARVIS])))
    wrong = [t for t, x in own.items() if when(x, mode_for(t)) >= 0]
    print(f"ROW|JARVIS's own voice stops it|{len(wrong)} of {len(own)}|{'; '.join(wrong)[:400]}")
    for kind, texts in (("talk in the room stops it", ROOM), ("a sentence with stop in it stops it", WARD_STOP)):
        jobs = [(t, v, 0) for t in texts for v in voices]
        wrong = [j[0] for j, x in zip(jobs, make(jobs)) if when(x) >= 0]
        print(f"ROW|{kind}|{len(wrong)} of {len(jobs)}|{'; '.join(sorted(set(wrong)))[:400]}")

    jobs = [(t, v, r) for t in STOPS for v in voices for r in (-2, 0, 3)]
    said = make(jobs)
    long = np.concatenate([own[t] for t in JARVIS if len(t) > 60 and mode_for(t) == OVER_VOICE])
    for level, mode in ((None, QUIET), (-20, OVER_VOICE), (-12, OVER_VOICE), (-6, OVER_VOICE), (0, OVER_VOICE), (-20, CAREFUL), (-6, CAREFUL)):
        heard, late, missed = 0, [], []
        for n, (job, x) in enumerate(zip(jobs, said)):
            if level is None:
                mixed, start = x, 0.0
            else:
                begin = (n * 7919) % (len(long) - len(x) - 2 * RATE)
                bed = long[begin:begin + len(x) + RATE].copy() * 10 ** (level / 20)
                bed[RATE // 2:RATE // 2 + len(x)] += x
                mixed, start = bed, 0.5
            t = when(mixed, mode)
            if t >= start:
                heard += 1
                late.append(t - start - len(x) / RATE)
            else:
                missed.append(job[0])
        name = "in silence" if level is None else f"over JARVIS's voice at {level} dB ({mode})"
        print(f"ROW|stop heard {name}|{heard} of {len(jobs)}|{np.median(late) if late else 0:.2f} s after the last word (median), {max(late, default=0):.2f} at most|"
              f"missed: {', '.join(sorted(set(missed)))}")


if __name__ == "__main__":
    main()
