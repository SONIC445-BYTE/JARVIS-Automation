"""JARVIS's ears. Everything is heard on this PC; no sound leaves it.

  the quick ear    a small Vosk model, ready about a second after the start. It
                   listens as you speak, notices the end of the sentence, and hears
                   the short answers (yes, no, a number)
  the main ear     Whisper (whisper_ear.py), for the whole sentence. It loads in the
                   background; until it is ready the quick ear does the work
  the second ear   the quick model again, listening only for medicines and places
                   (second_ear.py). It can raise a question, never change a word

JARVIS_EAR=vosk brings back the large Vosk model used before (1.8 GB on the disk,
about 5 GB of memory, 20 seconds and more to load).
"""

import os
import json
import queue
import threading
import time
from typing import Optional, Callable
from pathlib import Path

from AgentCore import halt


FILLER_ONLY = {"the", "a", "an", "uh", "um", "huh", "hmm", "ah", "oh", "and", "i"}
MIN_PEAK = 0.01  # float scale; ~1% of full scale
LONGEST = 28.0   # seconds; Whisper hears 30 at a time
LAG = 0.45       # seconds; the quick ear writes a word up to this long after it was said
PATIENCE = 10.0  # seconds; on a PC that needs longer, the quick ear's words are used


def is_real_speech(text: str, peak: float) -> bool:
    """D41: a transcript counts only if sound actually arrived and it
    isn't a lone filler word the recogniser produces from near-silence."""
    t = (text or "").strip().lower()
    if not t or peak < MIN_PEAK:
        return False
    return t not in FILLER_ONLY


class _Alongside:
    """The second ear at work while the sentence is still being spoken, in a thread of
    its own, so that nobody waits for it afterwards. There is one second ear: if it is
    still busy with the last sentence, this one's sound waits in line; it is never skipped."""

    def __init__(self, ear, free: threading.Lock):
        self._ear, self._free, self._pieces, self._got, self._wanted = ear, free, queue.Queue(), None, True
        self._thread = threading.Thread(target=self._run, name="jarvis-second-ear-listens", daemon=True)
        self._thread.start()

    def _run(self):
        try:
            with self._free:
                if self._wanted:
                    self._ear.begin()
                while self._wanted:
                    piece = self._pieces.get()
                    if piece is None:
                        break
                    self._ear.accept(piece) if piece else self._ear.begin()
                if self._wanted:
                    self._got = self._ear.guesses()
        except Exception as e:
            print(f"[Second ear] not used this time: {type(e).__name__}")

    def hear(self, piece: bytes) -> None:
        self._pieces.put(piece)

    def start_afresh(self) -> None:
        self._pieces.put(b"")

    def finish(self) -> None:
        """No more sound; the last thinking can go on beside the main ear's."""
        self._pieces.put(None)

    def drop(self) -> None:
        """Nobody will ask for its guesses."""
        self._wanted = False
        self._pieces.put(None)

    def guesses(self):
        """None if it failed or needs more than five seconds."""
        self._thread.join(5)
        if self._thread.is_alive():
            print("[Second ear] too slow this time")
            self._wanted = False
        return self._got


class _Ahead:
    """Whisper already at work in the pause that may be the end of the sentence. If the
    person goes on speaking, its work is thrown away."""

    def __init__(self, ear, sound: bytes):
        self._ear, self._got, self._problem, self._wanted = ear, None, None, True
        self.length = len(sound) / 32000  # seconds
        self._thread = threading.Thread(target=self._run, args=(sound,), name="jarvis-main-ear-listens", daemon=True)
        self._thread.start()

    def _run(self, sound):
        try:
            self._got = self._ear.listen(sound, wanted=lambda: self._wanted)
        except Exception as e:
            self._problem = e

    def drop(self) -> None:
        """If it hasn't begun, it never will, so the next one needn't wait for it."""
        self._wanted = False

    def result(self):
        self._thread.join(PATIENCE)
        if self._thread.is_alive():
            self.drop()
            raise TimeoutError(f"more than {PATIENCE:.0f} seconds")
        if self._problem is not None:
            raise self._problem
        return self._got


class LocalSTT:
    """Hears one sentence at a time (see the top of this file)."""

    MODEL_DIR = Path(__file__).parent / "models"
    #: The model used before Whisper, still there for JARVIS_EAR=vosk.
    MODEL_NAME = "vosk-model-en-us-0.22"
    MODEL_URL = "https://alphacephei.com/vosk/models/vosk-model-en-us-0.22.zip"

    def __init__(self, on_result: Optional[Callable[[str], None]] = None):
        """
        Initialize local STT.
        
        Args:
            on_result: Callback when speech recognized
        """
        self.on_result = on_result
        self.is_listening = False
        self._stop_event = threading.Event()
        self._model = None
        self._recognizer = None
        self._first = None       # the recogniser with word times (second_ear.Timed)
        self._second = None      # listens again for medicines and places
        self._doubt = None
        self._whisper = None     # the main ear, once it has loaded
        self._answers = None     # the quick ear with only answers to choose from
        self._beside = None      # the second ear at work on this sentence
        self.elsewhere = None    # gives an answer that came from the paired phone, or None
        self._ahead = None       # Whisper at work on it, if it seems to be finished
        self._second_free = threading.Lock()  # one second ear, one listener at a time
        self._main_ear, self._failures, self._begun = "", 0, time.time()  # "", "ready", "missing"; failures in a row
        self._told, self.last_heard, self._numbers = False, {}, None
        self._audio_queue = queue.Queue()

        self._initialize()
    
    def _initialize(self):
        """The quick ear now, the others in the background."""
        try:
            from vosk import KaldiRecognizer, Model

            from . import answers, second_ear
            self._large = os.environ.get("JARVIS_EAR", "whisper").strip().lower() == "vosk"
            name, url, size = (self.MODEL_NAME, self.MODEL_URL, "1.8 GB") if self._large else (second_ear.MODEL_NAME, second_ear.MODEL_URL, "128 MB")
            if not (self.MODEL_DIR / name).exists():
                self._download_model(name, url, size)
            if not (self.MODEL_DIR / name).exists():
                print("WARNING LocalSTT: Model not available")
                return
            self._model = Model(str(self.MODEL_DIR / name))
            self._recognizer = KaldiRecognizer(self._model, 16000)
            self._recognizer.SetWords(True)
            self._first = second_ear.Timed(self._recognizer)
            self._answers = answers.listener(self._model)
            threading.Thread(target=self._load_second_ear, name="jarvis-second-ear", daemon=True).start()
            if self._large:
                self._main_ear = "ready"
            else:
                threading.Thread(target=self._load_whisper, name="jarvis-main-ear", daemon=True).start()
            print(f"[Ear] ready: {name}")
        except ImportError:
            print("WARNING LocalSTT: Vosk not installed")
        except Exception as e:
            print(f"ERROR LocalSTT: {e}")

    def _load_whisper(self):
        try:
            from .whisper_ear import WhisperEar
            ear = WhisperEar(self.MODEL_DIR)
            ear.listen(b"\0" * 32000)  # the first time is slow; not while someone waits
            self._whisper, self._main_ear = ear, "ready"
            print("[Ear] main ear ready: Whisper small.en")
        except Exception as e:
            self._main_ear = "missing"
            print(f"[Ear] Whisper isn't available ({type(e).__name__}: {e}); the quick ear goes on alone")

    def _load_second_ear(self):
        """In the background: JARVIS answers with one ear until this is ready."""
        if os.environ.get("JARVIS_SECOND_EAR", "1").strip() == "0":
            return
        try:
            from . import second_ear
            if not (self.MODEL_DIR / second_ear.MODEL_NAME).exists():
                self._download_model(second_ear.MODEL_NAME, second_ear.MODEL_URL, "128 MB")
            ear = second_ear.SecondEar(self.MODEL_DIR, model=None if self._large else self._model)
            self._second = ear
            print(f"[Second ear] ready: {ear.knows} medicines, conditions and places")
        except Exception as e:
            print(f"[Second ear] not available ({type(e).__name__}); JARVIS listens once")

    def _understand(self, quick: dict, sound: bytes, answer: bool) -> str:
        """The words of one finished sentence. `quick` is what the quick ear wrote."""
        from .answers import no_yes_from
        self._doubt = self._numbers = None
        beside, self._beside = self._beside, None
        if beside is not None:
            beside.finish()
        text, words = quick.get("text") or "", self._first.words(quick) if self._first is not None else []
        if answer and self._answers is not None:
            short = self._answers(sound, text)
            if short:
                return short
        by_whisper, quick_words, quick_timed = False, [w.text for w in words], words
        if self._whisper is not None:
            try:
                from .whisper_ear import sentence, with_am_or_pm
                until = words[-1].end if words else 0.0  # the quick ear's last word: loudness alone can't tell the end
                ahead, self._ahead = self._ahead, None
                if ahead is not None and until > ahead.length:
                    ahead.drop()  # something was said after it began
                    ahead = None
                better, its_words = sentence((ahead or _Ahead(self._whisper, sound)).result(), sound, until, quick_words)
                self._failures = 0
                if better:
                    words = with_am_or_pm(its_words, quick_words)
                    text, by_whisper = " ".join(w.text for w in words), True
            except Exception as e:
                self._failures += 1
                print(f"[Ear] Whisper failed this time ({type(e).__name__}); used the quick ear")
        self.last_heard = {"quick": quick_words, "main": [(w.text, round(w.sure, 2)) for w in words]}  # for the hearing tests
        if beside is not None:
            guesses = beside.guesses()
            if guesses is not None:
                self._doubt = self._second.compare(words, guesses, by_whisper)
        elif self._second is not None:
            if self._second_free.acquire(timeout=5):
                try:
                    self._doubt = self._second.doubt(words, sound, by_whisper)
                finally:
                    self._second_free.release()
            else:
                print("[Second ear] still busy; not used this time")
        if by_whisper:  # with one ear there is nothing to compare
            from .digits import outside
            names = getattr(self._second, "listed", ())
            hidden = self._doubt.places() if hasattr(self._doubt, "places") else []
            self._numbers = outside(quick_timed, [(w.start, w.end) for i, w in enumerate(words) if w.text in names or any(a <= i < b for a, b in hidden)])
        return no_yes_from(text) if answer else text

    def trouble(self) -> str:
        """What the person should know about the ears, once; "" if nothing."""
        if self._told or not self._recognizer:
            return ""
        slow = self._main_ear == "" and time.time() - self._begun > 60
        if not slow and self._main_ear != "missing" and self._failures < 3:
            return ""
        self._told = True
        return ("My main ear is still loading" if slow else "My main ear isn't working") + ", so I hear less well, above all medicine names. Please check what I repeat."

    def take_numbers(self) -> Optional[list]:
        """The words of the quick ear, once: the numbers in them must be those of the
        sentence. None: only one ear heard it."""
        words, self._numbers = self._numbers, None
        return words

    def take_doubt(self):
        """The doubt about the last sentence, once."""
        found, self._doubt = self._doubt, None
        return found

    def _download_model(self, name: str = "", url: str = "", size: str = "1.8 GB"):
        """Download a Vosk model if not present."""
        name, url = name or self.MODEL_NAME, url or self.MODEL_URL
        import tempfile
        import urllib.request
        import zipfile
        
        self.MODEL_DIR.mkdir(parents=True, exist_ok=True)
        zip_path = self.MODEL_DIR / f"{name}.zip"
        
        try:
            print(f"Downloading speech model {name} ({size}, this can take a while)...")
            urllib.request.urlretrieve(url, zip_path)
            
            print("Extracting model...")
            # Unpacked beside its place and then moved: a half-unpacked model must
            # never look like a finished one after a crash (review F5).
            with tempfile.TemporaryDirectory(dir=self.MODEL_DIR) as part:
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    zip_ref.extractall(part)
                os.replace(Path(part) / name, self.MODEL_DIR / name)
            
            zip_path.unlink()  # Remove zip
            print("Model ready!")
            
        except Exception as e:
            print(f"ERROR downloading model: {e}")
    
    def listen_once(self, timeout: float = 5.0, answer: bool = False) -> Optional[str]:
        """One sentence, or None. `answer`: JARVIS has just asked something, so a short
        answer is likely (the small ear hears those best)."""
        if not self._recognizer:
            return None
        
        try:
            import sounddevice as sd
            import numpy as np

            from .answers import meaning

            # D41: start clean, and only accept words if real sound arrived.
            # Leftover audio/half-words from the last turn made JARVIS
            # "hear" the word "the" over and over on a silent mic.
            try:
                while True:
                    self._audio_queue.get_nowait()
            except queue.Empty:
                pass
            if self._first is None or self._first.ear is not self._recognizer:
                from .second_ear import Timed
                self._first = Timed(self._recognizer)
            self._first.begin()
            self._doubt, self._numbers, self._ahead, sound = None, None, None, bytearray()
            quiet, loudest = 0, 0.0  # pieces of 0.2 s since the last loud one
            same, before = 0, ""     # pieces since the quick ear last wrote something new
            self._beside = _Alongside(self._second, self._second_free) if self._second is not None and not answer else None
            peak = {"max": 0.0}

            def callback(indata, frames, time_info, status):
                if self._stop_event.is_set():
                    return
                peak["max"] = max(peak["max"], float(np.abs(indata[:, 0]).max()) if len(indata) else 0.0)
                audio_bytes = (indata[:, 0] * 32768).astype(np.int16).tobytes()
                self._audio_queue.put(audio_bytes)

            def accept(result):
                """Only when the quick ear heard real speech: Whisper invents words on silence."""
                if not is_real_speech(result.get("text") or "", peak["max"]):
                    return None
                return self._understand(result, bytes(sound), answer)
            
            with sd.InputStream(
                samplerate=16000,
                blocksize=3200,
                channels=1,
                dtype=np.float32,
                callback=callback
            ):
                start_time, speaking = time.time(), False
                # `timeout` is for silence; a sentence that has begun may be finished.
                while time.time() - start_time < (max(timeout, LONGEST) if speaking else timeout):
                    if self._stop_event.is_set():
                        break
                    if halt.asked():  # Escape in the middle of a plan's question
                        return None
                    if answer and self.elsewhere is not None:  # "yes" or "no" on the paired phone
                        given = self.elsewhere()
                        if given:
                            return given

                    try:
                        audio = self._audio_queue.get(timeout=0.1)
                        sound += audio
                        level = float(np.sqrt(np.mean((np.frombuffer(audio, dtype=np.int16) / 32768.0) ** 2))) if audio else 0.0
                        loudest = max(loudest, level)
                        quiet = quiet + 1 if level < 0.2 * loudest else 0
                        if not quiet:
                            self._forget_ahead()
                        if self._beside is not None:
                            self._beside.hear(audio)
                        if self._first.accept(audio):
                            text = accept(json.loads(self._recognizer.Result()))
                            if text:
                                return text
                            # Nothing usable in it: the next sentence starts afresh.
                            sound.clear()
                            self._forget_ahead()
                            self._first.begin()
                            if self._beside is not None:
                                self._beside.start_afresh()
                            elif self._second is not None and not answer:  # it was used up on what was no sentence
                                self._beside = _Alongside(self._second, self._second_free)
                        so_far = json.loads(self._recognizer.PartialResult()).get("partial") or ""
                        speaking, same, before = bool(so_far), same + 1 if so_far == before else 0, so_far
                        # Loudness can be fooled (a slammed door, a soft ending); words can't.
                        # (Vosk can give their times here too, but then it holds back the last
                        # word, and every answer took a second longer.)
                        if self._ahead is not None and not same and len(sound) / 32000 - self._ahead.length > LAG:
                            self._forget_ahead()
                        if answer and quiet >= 3 and meaning(so_far):
                            break  # a whole answer and a pause: no need to wait longer
                        if speaking and (quiet >= 10 and same >= 10 or same >= 25):
                            break  # Vosk once missed the end and listened on for 25 seconds
                        if (speaking and self._ahead is None and not answer and self._whisper is not None
                                and (quiet == 2 or quiet > 2 and same >= 2)):
                            self._ahead = _Ahead(self._whisper, bytes(sound))
                    except queue.Empty:
                        continue
                
                # Get final result
                return accept(json.loads(self._recognizer.FinalResult()))
                
        except Exception as e:
            print(f"ERROR LocalSTT: {e}")
            return None
        finally:
            self._forget_ahead()
            if self._beside is not None:
                self._beside.drop()
                self._beside = None

    def _forget_ahead(self) -> None:
        if self._ahead is not None:
            self._ahead.drop()
            self._ahead = None

    def start_continuous(self, on_speech: Callable[[str], None]):
        """
        Start continuous speech recognition.
        
        Args:
            on_speech: Called with each recognized phrase
        """
        self.is_listening = True
        self._stop_event.clear()
        
        def listen_loop():
            while not self._stop_event.is_set():
                text = self.listen_once(timeout=10)
                if text and on_speech:
                    on_speech(text)
        
        self._listen_thread = threading.Thread(target=listen_loop, daemon=True)
        self._listen_thread.start()
    
    def stop(self):
        """Stop listening."""
        self.is_listening = False
        self._stop_event.set()


def test_local_stt():
    """Test local speech-to-text."""
    print("=" * 50)
    print("Local STT Test")
    print("Speak a command...")
    print("=" * 50)
    
    stt = LocalSTT()
    text = stt.listen_once(timeout=10)
    
    if text:
        print(f"✓ Recognized: '{text}'")
    else:
        print("✗ No speech detected")


if __name__ == "__main__":
    test_local_stt()
