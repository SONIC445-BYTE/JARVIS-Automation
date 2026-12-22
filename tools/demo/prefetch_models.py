"""Download JARVIS's two offline speech models with JARVIS's own code, before
the recording starts (so the video isn't 5 minutes of a download bar)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from WakeService.wake_detector import MODEL_DIR, MODEL_NAME, WakeDetector
from WakeService.local_stt import LocalSTT

WakeDetector()  # downloads vosk-model-small-en-us if missing
stt = LocalSTT()
if not (stt.MODEL_DIR / stt.MODEL_NAME).exists():
    stt._download_model()
for p in (MODEL_DIR / MODEL_NAME, stt.MODEL_DIR / stt.MODEL_NAME):
    print(p, "OK" if p.exists() else "MISSING")
    if not p.exists():
        raise SystemExit(1)
