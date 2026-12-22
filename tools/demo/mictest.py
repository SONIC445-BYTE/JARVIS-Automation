"""Which ways of opening the default/virtual microphone work on this machine."""
import time
import sounddevice as sd

print("default", sd.default.device)
devs = sd.query_devices()
cands = [None] + [i for i, d in enumerate(devs) if "CABLE Output" in d["name"] and d["max_input_channels"] > 0]
for idx in cands:
    name = "default" if idx is None else f"{idx} {devs[idx]['name']} / {sd.query_hostapis(devs[idx]['hostapi'])['name']}"
    for rate in (16000, 48000):
        try:
            with sd.RawInputStream(device=idx, samplerate=rate, channels=1, dtype="int16", blocksize=4000,
                                   callback=lambda *a: None):
                time.sleep(0.3)
            res = "OK"
        except Exception as e:
            res = "FAIL " + str(e)[:80]
        print(f"{name:65} {rate:6} {res}")
