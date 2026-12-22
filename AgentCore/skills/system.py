"""
Volume, brightness, microphone check, speaker check (ported from Features/,
v3.24). All local; nothing leaves the PC.

Fixes over the old code:
- Results are measured, not assumed. Volume and brightness are read back
  after being set and the read-back value is what JARVIS says.
- The old speaker test produced a "health percentage" without measuring
  anything it played. A speaker can't be measured without a second device,
  so this one plays a short tone and asks the user whether they heard it.
- Windows-only libraries (pycaw, wmi) are imported only when used, and a
  missing library or unsupported display is reported, not hidden.
- Works with old and new pycaw (the 2025 release replaced Activate() with
  the EndpointVolume property).
"""
from __future__ import annotations

import re
from typing import Callable, List, Optional

from .base import Skill, SkillResult, audit_skill


# ---------- volume ----------

def _endpoint_volume():
    from pycaw.pycaw import AudioUtilities  # Windows only
    dev = AudioUtilities.GetSpeakers()
    ev = getattr(dev, "EndpointVolume", None)
    if ev is not None:
        return ev
    from ctypes import POINTER, cast
    from comtypes import CLSCTX_ALL
    from pycaw.pycaw import IAudioEndpointVolume
    iface = dev.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None)
    return cast(iface, POINTER(IAudioEndpointVolume))


class VolumeBackend:
    def get(self) -> int:
        return int(round(_endpoint_volume().GetMasterVolumeLevelScalar() * 100))

    def set(self, pct: int) -> None:
        _endpoint_volume().SetMasterVolumeLevelScalar(max(0, min(100, pct)) / 100.0, None)

    def set_mute(self, mute: bool) -> None:
        _endpoint_volume().SetMute(1 if mute else 0, None)


# ---------- brightness ----------

class BrightnessBackend:
    """Built-in laptop panels only (WMI). External monitors need DDC/CI,
    which this does not do yet, and get an honest error instead."""

    def get(self) -> int:
        import wmi  # Windows only
        return int(wmi.WMI(namespace="wmi").WmiMonitorBrightness()[0].CurrentBrightness)

    def set(self, pct: int) -> None:
        import wmi
        wmi.WMI(namespace="wmi").WmiMonitorBrightnessMethods()[0].WmiSetBrightness(int(max(0, min(100, pct))), 0)


# ---------- mic / speaker ----------

class AudioCheckBackend:
    def record_level(self, seconds: float = 3.0) -> dict:
        import numpy as np
        import sounddevice as sd
        rate = 16000
        data = sd.rec(int(seconds * rate), samplerate=rate, channels=1, dtype="int16")
        sd.wait()
        x = data[:, 0].astype(np.float64)
        rms = float(np.sqrt(np.mean(x ** 2))) if len(x) else 0.0
        peak = int(np.max(np.abs(x))) if len(x) else 0
        return {"rms": rms, "peak": peak, "device": str(sd.query_devices(kind="input")["name"])}

    def play_tone(self, freq: float = 660.0, seconds: float = 0.8) -> str:
        import numpy as np
        import sounddevice as sd
        rate = 44100
        t = np.linspace(0, seconds, int(rate * seconds), False)
        tone = (0.3 * np.sin(2 * np.pi * freq * t)).astype(np.float32)
        sd.play(tone, rate)
        sd.wait()
        return str(sd.query_devices(kind="output")["name"])


def judge_mic(level: dict) -> str:
    rms, peak = level["rms"], level["peak"]
    if peak == 0:
        return f"The microphone ({level['device']}) recorded pure silence. It is probably muted, disconnected, or blocked in Windows privacy settings."
    if peak >= 32700:
        return f"The microphone ({level['device']}) is working but clipping; it's too loud. Lower the input gain."
    if rms < 30:
        return f"The microphone ({level['device']}) works but the level is very low. Speak closer or raise the input gain."
    return f"The microphone ({level['device']}) is working; I picked up a normal level."


def _pct(text: str) -> Optional[int]:
    m = re.search(r"\b(\d{1,3})\s*(?:%|percent)?\b", text)
    if not m:
        return None
    v = int(m.group(1))
    return v if 0 <= v <= 100 else None


def make_skills(volume: Optional[VolumeBackend] = None, brightness: Optional[BrightnessBackend] = None,
                audio: Optional[AudioCheckBackend] = None, step: int = 10) -> List[Skill]:
    volume = volume or VolumeBackend()
    brightness = brightness or BrightnessBackend()
    audio = audio or AudioCheckBackend()

    def _unavailable(what: str, e: Exception) -> SkillResult:
        if isinstance(e, ImportError):
            return SkillResult(f"I can't control {what} on this computer: a Windows-only component is missing ({e.name}).", ok=False)
        return SkillResult(f"I couldn't change {what}: {e}", ok=False)

    def _set_level(name, backend, m, text):
        cur_word = m.group("dir") if "dir" in m.re.groupindex else None
        try:
            before = backend.get()
            if cur_word:
                target = before + (step if cur_word.lower() in ("up", "increase", "raise") else -step)
            else:
                target = _pct(m.group("val"))
                if target is None:
                    return SkillResult(f"Tell me a {name} between 0 and 100.", ok=False)
            target = max(0, min(100, target))
            backend.set(target)
            after = backend.get()
        except Exception as e:
            r = _unavailable(name, e)
            r.audit_warning = audit_skill(name, "set", "", text, False, str(e))
            return r
        ok = abs(after - target) <= 1
        warn = audit_skill(name, "set", str(target), text, ok, "" if ok else f"read back {after}")
        if ok:
            return SkillResult(f"{name.capitalize()} is now {after} percent.", audit_warning=warn)
        return SkillResult(f"I asked for {target} percent but {name} reads {after} percent.", ok=False, audit_warning=warn)

    def get_level(name, backend):
        def h(m, text):
            try:
                return SkillResult(f"{name.capitalize()} is at {backend.get()} percent.")
            except Exception as e:
                return _unavailable(name, e)
        return h

    def mute(m, text):
        on = not re.search(r"\bunmute\b", text, re.IGNORECASE)
        try:
            volume.set_mute(on)
        except Exception as e:
            r = _unavailable("the volume", e)
            r.audit_warning = audit_skill("volume", "mute" if on else "unmute", "", text, False, str(e))
            return r
        warn = audit_skill("volume", "mute" if on else "unmute", "", text, True)
        return SkillResult("Muted." if on else "Unmuted.", audit_warning=warn)

    def mic_check(m, text):
        try:
            return SkillResult(judge_mic(audio.record_level()))
        except Exception as e:
            return SkillResult(f"I couldn't open the microphone: {e}", ok=False)

    def speaker_check(m, text):
        try:
            dev = audio.play_tone()
        except Exception as e:
            return SkillResult(f"I couldn't play through the speaker: {e}", ok=False)
        return SkillResult(f"I just played a test tone on {dev}. If you didn't hear it, check that it's the right output device and not muted.")

    V, B = "volume", "brightness"
    return [
        Skill("volume_set", [rf"^(?:set |change |make )?(?:the )?{V}(?: level)?(?: to| at)? (?P<val>\d{{1,3}})(?: ?%| percent)?$",
                             rf"^(?:set|change|make) (?:the )?{V} (?:to|at) (?P<val>\d{{1,3}})(?: ?%| percent)?$"],
              lambda m, t: _set_level(V, volume, m, t), changes_state=True),
        Skill("volume_step", [rf"^(?:turn |put )?(?:the )?{V} (?P<dir>up|down)$",
                              rf"^(?:turn |put )(?P<dir>up|down) (?:the )?{V}$",
                              rf"^(?P<dir>increase|decrease|raise|lower) (?:the )?{V}$"],
              lambda m, t: _set_level(V, volume, m, t), changes_state=True),
        Skill("volume_get", [rf"^(?:what(?:'s| is) (?:the )?(?:current )?{V}|(?:check|current) (?:the )?{V})(?: level)?\??$"],
              get_level(V, volume)),
        Skill("mute", [r"^(?:un)?mute(?: (?:the )?(?:sound|volume|speakers?|audio|computer))?$"], mute, changes_state=True),
        Skill("brightness_set", [rf"^(?:set |change |make )?(?:the )?(?:screen )?{B}(?: level| percentage)?(?: to| at)? (?P<val>\d{{1,3}})(?: ?%| percent)?$"],
              lambda m, t: _set_level(B, brightness, m, t), changes_state=True),
        Skill("brightness_step", [rf"^(?:turn |put )?(?:the )?(?:screen )?{B} (?P<dir>up|down)$",
                                  rf"^(?P<dir>increase|decrease|raise|lower) (?:the )?(?:screen )?{B}$"],
              lambda m, t: _set_level(B, brightness, m, t), changes_state=True),
        Skill("brightness_get", [rf"^(?:what(?:'s| is) (?:the )?(?:current )?(?:screen )?{B}|(?:check|current) (?:the )?(?:screen )?{B})(?: level| percentage)?\??$"],
              get_level(B, brightness)),
        Skill("mic_check", [r"^(?:check|test) (?:the |my )?(?:mic|mike|microphone)(?: health)?$",
                            r"^(?:is )?(?:the |my )?(?:mic|mike|microphone) (?:working|health)\??$"], mic_check),
        Skill("speaker_check", [r"^(?:check|test) (?:the |my )?speakers?(?: health)?$",
                                r"^(?:is |are )?(?:the |my )?speakers? (?:working|health)\??$"], speaker_check),
    ]
