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
    "the ears": "from WakeService.local_stt import LocalSTT\ns = LocalSTT()\nrow('quick ear ready' if s._recognizer else 'NOT LOADED')\nseen = set()\n"
                "while len(seen) < 2 and time.time() - t0 < 300:\n"
                "    for what, ear in (('second ear ready', s._second), ('main ear (Whisper) ready', s._whisper)):\n"
                "        if ear is not None and what not in seen: seen.add(what); row(what)\n"
                "    time.sleep(0.05)\nrow('ALL READY' if len(seen) == 2 else 'NOT ALL LOADED')",
    "the ear before": "os.environ['JARVIS_EAR'] = 'vosk'\nfrom WakeService.local_stt import LocalSTT\ns = LocalSTT()\nrow('ready' if s._recognizer else 'NOT LOADED')",
}


def main() -> None:
    from WakeService.local_stt import LocalSTT
    from WakeService.wake_detector import WakeDetector
    import os
    import time
    print("fetching the models once")
    WakeDetector()
    for ear in ("whisper", "vosk"):
        os.environ["JARVIS_EAR"] = ear
        s = LocalSTT()
        for _ in range(900):
            if s._second and (s._whisper or ear == "vosk"):
                break
            time.sleep(1)
        del s
    os.environ.pop("JARVIS_EAR")
    for again in ("first time", "second time"):
        for name, code in PARTS.items():
            out = subprocess.run([sys.executable, "-c", TIMER + code, f"{name}, {again}"], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace")
            rows = [t for t in out.stdout.splitlines() if t.startswith("ROW|")]
            print("\n".join(rows) if rows else f"ROW|time|{name}, {again}|FAILED|{out.stderr[-300:]}|", flush=True)


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    main()
