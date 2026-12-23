"""
Local Speech-to-Text - Vosk Offline Engine
============================================
Full speech recognition for active mode.

Runs locally, no API calls.
"""

import os
import json
import queue
import threading
from typing import Optional, Callable
from pathlib import Path


FILLER_ONLY = {"the", "a", "an", "uh", "um", "huh", "hmm", "ah", "oh", "and", "i"}
MIN_PEAK = 0.01  # float scale; ~1% of full scale


def is_real_speech(text: str, peak: float) -> bool:
    """D41: a transcript counts only if sound actually arrived and it
    isn't a lone filler word the recogniser produces from near-silence."""
    t = (text or "").strip().lower()
    if not t or peak < MIN_PEAK:
        return False
    return t not in FILLER_ONLY


class LocalSTT:
    """
    Local speech-to-text using Vosk.
    
    - Offline: No internet required
    - Fast: <500ms latency
    - Accurate: Works well for commands
    """
    
    # Model will be downloaded to this directory
    MODEL_DIR = Path(__file__).parent / "models"
    # Swapped from vosk-model-small-en-us-0.15 (40MB, WER 9.85 on
    # librispeech test-clean) to vosk-model-en-us-0.22 (1.8GB, WER 5.69) --
    # measured directly, not assumed: on a 6-phrase set including the exact
    # commands reported failing live ("open notepad", "open spotify"), the
    # small model mis-transcribed "open spotify" as "open spot if i" and
    # "open whatsapp" as "open what's app" (neither would match any
    # platform alias); the large model got both exactly right, 5/6 exact
    # matches vs 3/6 for small (6/6 vs 4/6 case-insensitive -- the one
    # remaining "mismatch" for both models was a capitalization difference,
    # not a transcription error). Real cost: ~35s to load (vs ~1-2s for the
    # small model) and ~2.7GB on disk (vs ~70MB) -- see the execution log's
    # STT accuracy entry for the full measurement and the lighter-weight
    # vosk-model-en-us-0.22-lgraph (128MB) alternative if that load time
    # proves too costly. WakeService/wake_detector.py's grammar-restricted
    # ["jarvis"]-only wake-word detector deliberately stays on the small
    # model -- a different, continuously-running, latency-sensitive task
    # not implicated in the reported command-misrecognition failures.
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
        self._audio_queue = queue.Queue()
        
        self._initialize()
    
    def _initialize(self):
        """Initialize Vosk model."""
        try:
            from vosk import Model, KaldiRecognizer
            
            model_path = self.MODEL_DIR / self.MODEL_NAME
            
            if not model_path.exists():
                print(f"DEBUG LocalSTT: Model not found, downloading...")
                self._download_model()
            
            if model_path.exists():
                self._model = Model(str(model_path))
                from .second_ear import Timed
                self._recognizer = KaldiRecognizer(self._model, 16000)
                self._recognizer.SetWords(True)
                self._first = Timed(self._recognizer)
                threading.Thread(target=self._load_second_ear, name="jarvis-second-ear", daemon=True).start()
                print("DEBUG LocalSTT: Vosk model loaded successfully")
            else:
                print("WARNING LocalSTT: Model not available")
                
        except ImportError:
            print("WARNING LocalSTT: Vosk not installed")
        except Exception as e:
            print(f"ERROR LocalSTT: {e}")
    
    def _load_second_ear(self):
        """In the background: JARVIS answers with one ear until this is ready."""
        if os.environ.get("JARVIS_SECOND_EAR", "1").strip() == "0":
            return
        try:
            from . import second_ear
            if not (self.MODEL_DIR / second_ear.MODEL_NAME).exists():
                self._download_model(second_ear.MODEL_NAME, second_ear.MODEL_URL, "128 MB")
            ear = second_ear.SecondEar(self.MODEL_DIR)
            self._second = ear
            print(f"[Second ear] ready: {ear.knows} medicines, conditions and places")
        except Exception as e:
            print(f"[Second ear] not available ({type(e).__name__}); JARVIS listens once")

    def _listen_again(self, answer: dict, sound: bytes) -> None:
        """Did the sentence hide a medicine's name? Keeps the doubt for take_doubt()."""
        if self._second is not None and self._first is not None:
            self._doubt = self._second.doubt(self._first.words(answer), sound)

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
    
    def listen_once(self, timeout: float = 5.0) -> Optional[str]:
        """
        Listen for a single phrase using the local Vosk recognizer.
        """
        if not self._recognizer:
            return None
        
        try:
            import sounddevice as sd
            import numpy as np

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
            self._doubt, sound = None, bytearray()
            peak = {"max": 0.0}

            def callback(indata, frames, time_info, status):
                if self._stop_event.is_set():
                    return
                peak["max"] = max(peak["max"], float(np.abs(indata[:, 0]).max()) if len(indata) else 0.0)
                audio_bytes = (indata[:, 0] * 32768).astype(np.int16).tobytes()
                self._audio_queue.put(audio_bytes)

            def accept(text):
                return text if is_real_speech(text, peak["max"]) else None
            
            with sd.InputStream(
                samplerate=16000,
                blocksize=8000,
                channels=1,
                dtype=np.float32,
                callback=callback
            ):
                start_time = __import__('time').time()
                
                while __import__('time').time() - start_time < timeout:
                    if self._stop_event.is_set():
                        break
                        
                    try:
                        audio = self._audio_queue.get(timeout=0.1)
                        sound += audio
                        if self._first.accept(audio):
                            result = json.loads(self._recognizer.Result())
                            if result.get("text") and accept(result["text"]):
                                self._listen_again(result, bytes(sound))
                                return result["text"]
                    except queue.Empty:
                        continue
                
                # Get final result
                result = json.loads(self._recognizer.FinalResult())
                text = accept(result.get("text") or "")
                if text:
                    self._listen_again(result, bytes(sound))
                return text
                
        except Exception as e:
            print(f"ERROR LocalSTT: {e}")
            return None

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
