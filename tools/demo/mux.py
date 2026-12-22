"""Combine the screen recording with what JARVIS heard and what it said,
aligned by their start times, and burn in captions of the spoken commands."""
import json
import subprocess
import sys
from pathlib import Path

out = Path(sys.argv[1]).resolve()
tl = json.loads((out / "timeline.json").read_text())
screen0 = tl["screen_start"]


def ts(sec):
    sec = max(sec, 0)
    h, r = divmod(sec, 3600); m, s = divmod(r, 60)
    return f"{int(h):02}:{int(m):02}:{s:06.3f}".replace(".", ",")


subs, n = [], 0
for e in tl["events"]:
    if e["kind"] not in ("SAY", "HEARD", "JARVIS", "WAIT"):
        continue
    text = {"SAY": f"Spoken to JARVIS: \"{e['text']}\"",
            "HEARD": "JARVIS heard: " + e["text"].split("User:", 1)[-1].strip(),
            "JARVIS": "JARVIS log: " + e["text"][-90:],
            "WAIT": e["text"]}[e["kind"]]
    n += 1
    start = e["t"] - screen0
    subs.append(f"{n}\n{ts(start)} --> {ts(start + 4)}\n{text}\n")
(out / "captions.srt").write_text("\n".join(subs), encoding="utf-8")

inputs, labels = ["-i", str(out / "screen.mp4")], []
for i, (name, t0) in enumerate(tl["audio_start"].items(), start=1):
    if (out / name).exists():
        inputs += ["-itsoffset", f"{t0 - screen0:.3f}", "-i", str(out / name)]
        labels.append(f"[{i}:a]")
amix = f"{''.join(labels)}amix=inputs={len(labels)}:normalize=0:duration=longest[a]"
final = out / "jarvis_live_run.mp4"
base = ["ffmpeg", "-y", "-loglevel", "error", *inputs]
style = "FontName=Arial,FontSize=20,PrimaryColour=&H00FFFF&,BackColour=&H80000000&,BorderStyle=3"
vf = f"subtitles=captions.srt:force_style='{style}'"
r = subprocess.run(base + ["-filter_complex", amix, "-map", "0:v", "-map", "[a]", "-vf", vf,
                           "-c:v", "libx264", "-preset", "veryfast", "-crf", "30", "-c:a", "aac", "-b:a", "96k",
                           str(final)], cwd=out)
if r.returncode != 0:
    print("captions failed; muxing without them")
    subprocess.run(base + ["-filter_complex", amix, "-map", "0:v", "-map", "[a]", "-c:v", "copy",
                           "-c:a", "aac", "-b:a", "96k", str(final)], cwd=out, check=True)
print(final, final.stat().st_size)
