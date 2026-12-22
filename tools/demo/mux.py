"""Combine the screen recording with JARVIS's voice (recorded from its own
speaker cable) and the spoken commands (the exact files played into its
microphone, placed at the moment they were played). Burns in captions."""
import json
import subprocess
import sys
from pathlib import Path

out = Path(sys.argv[1]).resolve()
tl = json.loads((out / "timeline.json").read_text())
screen0 = tl["screen_start"]


def ts(sec):
    sec = max(sec, 0)
    h, r = divmod(sec, 3600)
    m, s = divmod(r, 60)
    return f"{int(h):02}:{int(m):02}:{s:06.3f}".replace(".", ",")


subs = []
for e in tl["events"]:
    if e["kind"] not in ("SAY", "HEARD", "JARVIS", "WAIT", "FAIL", "RETRY"):
        continue
    text = {"SAY": f"Spoken to JARVIS: \"{e['text']}\"",
            "HEARD": "JARVIS heard: " + e["text"].split("User:", 1)[-1].strip(),
            "JARVIS": "JARVIS log: " + e["text"][-90:]}.get(e["kind"], e["text"])
    start = e["t"] - screen0
    subs.append(f"{len(subs) + 1}\n{ts(start)} --> {ts(start + 4)}\n{text}\n")
(out / "captions.srt").write_text("\n".join(subs), encoding="utf-8")

inputs = ["-i", str(out / "screen.mp4")]
chains, names = [], []


def add_audio(path, offset_s):
    idx = len(inputs) // 2  # every input is a "-i path" pair
    inputs.extend(["-i", str(path)])
    ms = max(int(offset_s * 1000), 0)
    chains.append(f"[{idx}:a]aresample=48000,adelay={ms}|{ms}[a{idx}]")
    names.append(f"[a{idx}]")


for name, t0 in tl["audio_start"].items():          # JARVIS's own voice
    if (out / name).exists():
        add_audio(out / name, t0 - screen0)
for e in tl["events"]:                                # the spoken commands
    if e["kind"] == "WAV" and Path(e["text"]).exists():
        add_audio(e["text"], e["t"] - screen0)

final = out / "jarvis_live_run.mp4"
base = ["ffmpeg", "-y", "-loglevel", "error", *inputs]
if names:
    graph = ";".join(chains) + ";" + "".join(names) + f"amix=inputs={len(names)}:normalize=0:duration=longest[a]"
    amap = ["-filter_complex", graph, "-map", "0:v", "-map", "[a]", "-c:a", "aac", "-b:a", "96k"]
else:
    amap = ["-map", "0:v"]
style = "FontName=Arial,FontSize=20,PrimaryColour=&H00FFFF&,BackColour=&H80000000&,BorderStyle=3"
r = subprocess.run(base + amap + ["-vf", f"subtitles=captions.srt:force_style='{style}'",
                                  "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", str(final)], cwd=out)
if r.returncode != 0:
    print("captions failed; muxing without them")
    subprocess.run(base + amap + ["-c:v", "copy", str(final)], cwd=out, check=True)
print(final, final.stat().st_size)
