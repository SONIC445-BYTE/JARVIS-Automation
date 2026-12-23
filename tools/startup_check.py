"""How long until JARVIS can hear you? Run on a real Windows machine, with the real models.

  python tools/startup_check.py

Each row is a fresh program, so nothing is warm but the disk. No microphone is needed:
only the loading is measured (D3: the aim is under 3 seconds).
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TIMER = """
import time, sys, os; t0 = time.time()
def row(what): print(f"ROW|time|{sys.argv[1]}|{what}|{time.time() - t0:.1f} s|{memory()} MB", flush=True)
def memory():
    try:
        import psutil; return psutil.Process().memory_info().rss // 2**20
    except Exception: return "?"
"""
PARTS = {
    "program without ears": "import jarvis\nfrom AgentCore.intent_router import IntentRouter\nfrom AgentCore.odav_loop import ODAVLoop\nIntentRouter(); ODAVLoop()\nrow('ready')",
    "wake word ear": "from WakeService.wake_detector import WakeDetector\nw = WakeDetector()\nrow('ready' if w._recognizer else 'NOT LOADED')",
    "first ear": "os.environ['JARVIS_SECOND_EAR'] = '0'\nfrom WakeService.local_stt import LocalSTT\ns = LocalSTT()\nrow('ready' if s._recognizer else 'NOT LOADED')",
    "both ears": "from WakeService.local_stt import LocalSTT\ns = LocalSTT()\nrow('first ready' if s._recognizer else 'NOT LOADED')\n"
                 "while s._second is None and time.time() - t0 < 300: time.sleep(0.1)\nrow('second ready' if s._second else 'SECOND NOT LOADED')",
}


def main() -> None:
    from WakeService.local_stt import LocalSTT
    from WakeService.wake_detector import WakeDetector
    print("fetching the models once")
    WakeDetector()
    s = LocalSTT()
    if s._second is None:
        import time
        for _ in range(600):
            if s._second:
                break
            time.sleep(1)
    del s
    for again in ("first time", "second time"):
        for name, code in PARTS.items():
            out = subprocess.run([sys.executable, "-c", TIMER + code, f"{name}, {again}"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
            rows = [t for t in out.stdout.splitlines() if t.startswith("ROW|")]
            print("\n".join(rows) if rows else f"ROW|time|{name}, {again}|FAILED|{out.stderr[-300:]}|", flush=True)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
