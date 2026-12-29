"""Hears one word, "stop", while JARVIS is speaking or acting. Nothing is stored or sent.

It uses the small model of the wake word, told to expect only "stop" and "jarvis", and its
own microphone stream, which is closed again before JARVIS listens for an answer.
"""
from __future__ import annotations

import json
import re
import threading

GRAMMAR = '["stop", "jarvis", "jarvis stop", "stop jarvis", "[unk]"]'
RATE, PIECE = 16000, 1600  # a tenth of a second
#: JARVIS's own voice comes back from the loudspeaker; it says these itself.
_SOUNDS_LIKE = re.compile(r"\bstop|\btop\b|\bshop|\bjarvis\b", re.IGNORECASE)


class Listener:
    """Sound in, "that was a stop" out. No microphone here, so it can be measured."""

    def __init__(self, recognizer):
        self._ear, self._before = recognizer, ""

    def hears_stop(self, sound: bytes) -> bool:
        if self._ear.AcceptWaveform(sound):
            words, self._before = (json.loads(self._ear.Result()).get("text") or "").split(), ""
            return "stop" in words and "[unk]" not in words
        words = (json.loads(self._ear.PartialResult()).get("partial") or "").split()
        # The same twice, a tenth of a second apart, and nothing else said before it.
        now = " ".join(words)
        twice, self._before = now == self._before, now
        return bool(twice and "stop" in words and "[unk]" not in words)

    def afresh(self) -> None:
        self._ear.Reset()
        self._before = ""


class StopEar:
    def __init__(self, model, on_stop):
        from vosk import KaldiRecognizer
        self._listener = Listener(KaldiRecognizer(model, RATE, GRAMMAR))
        self._on_stop = on_stop
        self._leave = threading.Event()
        self._thread = None
        self._own = False

    def jarvis_says(self, text: str) -> None:
        self._own = _SOUNDS_LIKE.search(text or "") is not None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive() and not self._leave.is_set():
            return
        self.stop()
        self._leave = threading.Event()
        self._thread = threading.Thread(target=self._run, args=(self._leave,), name="jarvis-stop-word", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Gives the microphone back before it returns."""
        self._leave.set()
        thread, self._thread = self._thread, None
        if thread is not None and thread is not threading.current_thread():
            thread.join(1.0)

    def _run(self, leave) -> None:
        try:
            import sounddevice as sd
            self._listener.afresh()
            with sd.RawInputStream(samplerate=RATE, blocksize=PIECE, dtype="int16", channels=1) as mic:
                while not leave.is_set():
                    if mic.read_available < PIECE:
                        leave.wait(0.02)
                        continue
                    sound, _ = mic.read(PIECE)
                    if self._own:
                        self._listener.afresh()
                    elif self._listener.hears_stop(bytes(sound)) and not leave.is_set():
                        self._on_stop()
                        self._listener.afresh()
        except Exception as e:  # no microphone: the key still works
            if not leave.is_set():
                print(f"[Stop] can't listen for the word now: {type(e).__name__}")
