"""JARVIS spoken to, on a real Windows desktop: a computer voice says each order aloud
into the ears, JARVIS acts, and the screen is checked. Nothing is typed in for the ears.

  python tools/voice_check.py

The person is simulated: it says "yes" to what it ordered, picks the right name if one
is offered, and "none" if not. The voice is the one built into Windows (American
English), in silence, so a real ward will be harder. Only invented sentences.
"""
from __future__ import annotations

import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import types
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
NAMES = ("ceftriaxone", "azithromycin", "paracetamol", "metformin", "jhargram", "salbutamol", "digoxin")


def row(*cells) -> None:
    print("ROW|" + "|".join(str(c).replace("\n", " ") for c in cells), flush=True)


def plain(text: str) -> str:
    """So that "1 gram", "one gram" and "1 g" are the same note."""
    from AgentCore.skills.spoken import normalize
    text = re.sub(r"[^\w./ ]", " ", normalize(text.lower()))
    return " ".join(re.sub(r"\bgrams?\b", "g", re.sub(r"\bmilligrams?\b", "mg", text)).split())


class Voice:
    """Text to sound with the voice of Windows, 16 kHz."""

    def __init__(self):
        self.made = {}

    def say(self, text: str):
        import numpy as np
        if text not in self.made:
            path = Path(tempfile.mkdtemp()) / "said.wav"
            script = ("Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                      "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, 'Sixteen', 'Mono'); "
                      "$s.SetOutputToWaveFile($env:SAID_TO, $f); $s.Speak($env:SAID); $s.Dispose()")
            subprocess.run(["powershell", "-NoProfile", "-Command", script], env={**os.environ, "SAID": text, "SAID_TO": str(path)}, check=True, capture_output=True)
            with wave.open(str(path)) as w:
                sound = np.frombuffer(w.readframes(w.getnframes()), dtype="int16").astype("float32") / 32768
            loud = np.nonzero(np.abs(sound) > 0.01)[0]
            self.made[text] = sound[:loud[-1] + 800]  # the voice's own silence at the end would count as waiting
        return self.made[text]


class Mic:
    """Stands in for the microphone: plays what the person says next, as fast as it is spoken."""

    def __init__(self, voice, replies):
        self.voice, self.replies, self.ended = voice, replies, 0.0
        mic = self

        class InputStream:
            def __init__(self, callback, blocksize=8000, **k):
                self.callback, self.size, self.on = callback, blocksize, True

            def __enter__(self):
                self.t = threading.Thread(target=self.play, daemon=True)
                self.t.start()
                return self

            def play(self):
                import numpy as np
                text = mic.replies.pop(0) if mic.replies else ""
                row("said", "PERSON", text or "(nothing)")
                sound = mic.voice.say(text) if text else np.zeros(16000, dtype="float32")
                noise = np.random.default_rng(1)
                sound = np.concatenate([np.zeros(4000), sound, np.zeros(32000)]).astype("float32")
                sound = sound + noise.normal(0, 0.0008, len(sound)).astype("float32")
                end = len(sound) - 32000
                begun = time.time()
                for i in range(0, len(sound), self.size):
                    if not self.on:
                        return
                    piece = sound[i:i + self.size]
                    self.callback(piece.reshape(-1, 1), len(piece), None, None)
                    if i <= end < i + self.size:
                        mic.ended = begun + end / 16000
                    time.sleep(max(0, begun + (i + self.size) / 16000 - time.time()))

            def __exit__(self, *a):
                self.on = False
                self.t.join(2)
        self.module = types.SimpleNamespace(InputStream=InputStream)


def main() -> None:
    os.environ.setdefault("JARVIS_PERMISSIONS_FILE", str(Path(tempfile.mkdtemp()) / "permissions.json"))
    os.environ["JARVIS_WORDS_UPDATE"] = "0"
    os.environ.setdefault("JARVIS_PRACTICE_OPD_DIR", tempfile.mkdtemp())
    import jarvis
    from AgentCore import permissions
    from AgentCore.intent_router import IntentRouter
    from AgentCore.odav_loop import ODAVLoop
    from platform_adapters import any_app as ui
    from platform_adapters.verify import window_text
    from WakeService.local_stt import LocalSTT

    start = time.time()
    ears = LocalSTT()
    row("time", "quick ear ready", f"{time.time() - start:.1f} s")
    while (ears._whisper is None or ears._second is None) and time.time() - start < 900:
        time.sleep(0.2)
    row("time", "all ears ready (the first time with downloading)", f"{time.time() - start:.1f} s", f"Whisper {'yes' if ears._whisper else 'NO'}, second ear {'yes' if ears._second else 'NO'}")
    voice, waits, short = Voice(), [], []

    def talk(order: str) -> list:
        """One order, spoken. The person answers JARVIS's questions."""
        said, replies = [], [order]
        mic = Mic(voice, replies)
        sys.modules["sounddevice"] = mic.module
        s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
        s.state, s._state_lock, s._running, s._last_activity = jarvis.JarvisState.LISTEN, threading.Lock(), True, time.time()
        s._stt, s._router, s._odav = ears, IntentRouter(), ODAVLoop()
        s._return_to_sleep = s._set_state = lambda *a, **k: None
        s._pending_install = s._pending_resume = s._pending_level6_apply = s._pending_skill = None
        s._availability_rescanner = s._session_memory = s._learning = None
        listen, heard = ears.listen_once, []

        def listen_once(*a, **k):
            if not replies:
                s._running = False
                return ""
            mic.ended = 0.0
            got = listen(*a, **k)
            if got and mic.ended:
                (short if k.get("answer") else waits).append(time.time() - mic.ended)
            heard.append(got)
            row("said", "HEARD", got)
            return got

        def speak(text, *a, **k):
            said.append(text)
            row("said", "JARVIS", text)
            if text.startswith("Did you say"):
                replies.append("yes" if any(n in text.lower() for n in NAMES if n in order) else "no")
            elif "Which is it?" in text:
                offered = re.findall(r"(One|Two|Three), ([\w -]+)\.", text)
                replies.append(next((n.lower() for n, name in offered if name.lower() in order), "none"))
            elif "say yes or no" in text.lower():
                replies.append("yes")
        s._stt = types.SimpleNamespace(listen_once=listen_once, take_doubt=ears.take_doubt)
        s._speak = speak
        try:
            s._conversation_loop(single_command=False)
        except Exception as e:
            row("said", "CRASHED", f"{type(e).__name__}: {e}")
        return said

    def fresh_notepad():
        subprocess.run(["taskkill", "/im", "notepad.exe", "/f"], capture_output=True)
        time.sleep(1)
        for old in Path(os.environ.get("LOCALAPPDATA", ".")).glob("Packages/Microsoft.WindowsNotepad_*/LocalState/TabState/*"):
            old.unlink(missing_ok=True)

    def note_is(wanted: str) -> bool:
        """Every word of it, in this order, and no other."""
        time.sleep(1)
        return any(plain(line) == plain(wanted) for line in (window_text("Notepad") or "").splitlines())

    right = []

    def check(what: str, good: bool, more="") -> None:
        right.append(good)
        row("check", what, "RIGHT" if good else "WRONG", more)

    talk("open calculator")
    check("open calculator", ui.find_window("Calculator")[0] is not None)
    fresh_notepad()
    talk("open notepad and type the patient is stable today in notepad")
    check("a note, asking every time", note_is("the patient is stable today"), (window_text("Notepad") or "")[:120])
    for said, note in (("give ceftriaxone one gram twice a day", "give ceftriaxone 1 g twice a day"), ("give azithromycin five hundred milligrams today", "give azithromycin 500 mg today"),
                       ("refer to jhargram for x ray", ""), ("give paracetamol for fever", ""), ("give digoxin zero point two five milligrams once daily", "give digoxin 0.25 mg once daily")):
        fresh_notepad()
        talk(f"type {said} in notepad")
        check(said, note_is(note or said), (window_text("Notepad") or "")[:120])
    talk("switch to auto mode")
    check("switch to auto mode", permissions.get("agent") == "auto")
    fresh_notepad()
    talk("open paint and then open notepad and type the ward round starts at nine in notepad")
    check("a job in auto", note_is("the ward round starts at nine") and ui.find_window("Paint")[0] is not None, (window_text("Notepad") or "")[:120])
    talk("ask me every time")
    check("ask me every time", permissions.get("agent") == "ask")
    said = talk("what are my reminders")
    check("what are my reminders", any("reminder" in t.lower() for t in said))
    said = talk("next patient")
    check("next patient", any("patient" in t.lower() or "token" in t.lower() for t in said))
    for what, took in (("an order", sorted(waits)), ("an answer", sorted(short))):
        row("time", f"from the last word to JARVIS knowing it, {what}", f"middle {took[len(took) // 2]:.1f} s", f"longest {took[-1]:.1f} s", f"{len(took)} times")
    row("check", "ALL", f"{sum(right)} of {len(right)} right")


if __name__ == "__main__":
    main()
