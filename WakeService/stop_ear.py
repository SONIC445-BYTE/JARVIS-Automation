"""Hears one word, "stop", while JARVIS is speaking or acting. Nothing is stored or sent.

It uses the small model of the wake word, told to expect only a few words, and its
own microphone stream, which is closed again before JARVIS listens for an answer.
"""
from __future__ import annotations

import json
import re
import threading

GRAMMAR = '["stop", "jarvis", "please", "now", "it", "that", "[unk]"]'
RATE, PIECE = 16000, 1600  # a tenth of a second
#: In JARVIS's own sentences these sound like "stop" (measured: "step" did).
_SOUNDS_LIKE = re.compile(r"\b(?:stop|step|top|shop|drop|chop|stock|start)", re.IGNORECASE)
QUIET, OVER_VOICE, CAREFUL = "quiet", "over its voice", "careful"


def mode_for(jarvis_says: str) -> str:
    """How to listen while JARVIS says this ("" = it is silent)."""
    if not (jarvis_says or "").strip():
        return QUIET
    return CAREFUL if _SOUNDS_LIKE.search(jarvis_says) else OVER_VOICE


class Listener:
    """Sound in, "that was a stop" out. No microphone here, so it can be measured
    (tools/stop_check.py)."""

    def __init__(self, recognizer):
        self._ear, self._before, self._same = recognizer, [], 0

    @staticmethod
    def _means_stop(words: list, mode: str) -> bool:
        if "stop" not in words:
            return False
        if mode == QUIET:  # an order and nothing else: not "the bleeding did not stop"
            return "[unk]" not in words
        last = words[-3:]  # JARVIS's own voice from the loudspeaker is in front of it
        return "stop" in last and (mode == OVER_VOICE or "jarvis" in last)

    def hears_stop(self, sound: bytes, mode: str = QUIET) -> bool:
        if self._ear.AcceptWaveform(sound):
            words = (json.loads(self._ear.Result()).get("text") or "").split()
            self._before, self._same = [], 0
            return self._means_stop(words, mode)
        words = (json.loads(self._ear.PartialResult()).get("partial") or "").split()
        self._same = self._same + 1 if words == self._before else 0
        self._before = words
        # Unchanged for a moment, so that "stop the infusion" isn't cut short.
        return self._same >= (2 if mode == QUIET else 1) and self._means_stop(words, mode)

    def afresh(self) -> None:
        self._ear.Reset()
        self._before, self._same = [], 0


class StopEar:
    def __init__(self, model, on_stop):
        from vosk import KaldiRecognizer
        self._listener = Listener(KaldiRecognizer(model, RATE, GRAMMAR))
        self._on_stop = on_stop
        self._leave = threading.Event()
        self._thread = None
        self._mode = QUIET

    def jarvis_says(self, text: str) -> None:
        self._mode = mode_for(text)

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
            mode = self._mode
            with sd.RawInputStream(samplerate=RATE, blocksize=PIECE, dtype="int16", channels=1) as mic:
                while not leave.is_set():
                    if mic.read_available < PIECE:
                        leave.wait(0.02)
                        continue
                    sound, _ = mic.read(PIECE)
                    if self._mode != mode:  # what JARVIS said last is no longer in the air
                        mode = self._mode
                        self._listener.afresh()
                    if self._listener.hears_stop(bytes(sound), mode) and not leave.is_set():
                        self._on_stop()
                        self._listener.afresh()
        except Exception as e:  # no microphone: the key still works
            if not leave.is_set():
                print(f"[Stop] can't listen for the word now: {type(e).__name__}")
