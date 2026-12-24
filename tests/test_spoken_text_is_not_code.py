"""Review C1 (22 Dec 2026, critical): what JARVIS says was put inside a PowerShell
script. It says page titles, video titles and button names, which strangers
write, so a title like "$(...)" could run a command."""
import os
import re
import subprocess
import sys
import types
from unittest import mock

import pytest

import Alert as alert_module
from AgentCore import tts_engine
from AgentCore.tts_engine import TTSEngine

NASTY = [
    "tips $(Start-Process calc)", "`$(calc)`", 'say "; Start-Process calc; "', "say \u201d; calc; \u201c",
    "$500 and $env:USERNAME", "it's 5 o'clock", "line one\nStart-Process calc", '"@\nStart-Process calc\n@"',
    "\u0928\u092e\u0938\u094d\u0924\u0947 \u09a8\u09ae\u09b8\u09cd\u0995\u09be\u09b0",
]


def _engine():
    with mock.patch.object(TTSEngine, "_check_piper", return_value=False):
        return TTSEngine()


@pytest.mark.parametrize("text", NASTY)
def test_the_script_is_the_same_whatever_is_said(text):
    done = mock.Mock(**{"poll.return_value": 0})
    with mock.patch.object(tts_engine.subprocess, "Popen", return_value=done) as popen, mock.patch.object(tts_engine.Speaker, "say", return_value=False):
        _engine().speak(text)
    command, env = popen.call_args.args[0], popen.call_args.kwargs["env"]
    assert command == ["powershell", "-NoProfile", "-NonInteractive", "-Command", tts_engine._SAY]
    assert env["JARVIS_SAY"] == text
    assert not popen.call_args.kwargs.get("shell")


class _Voice:
    """The speaker that stays, as a program would answer: one line for each text."""

    def __init__(self, answers):
        self.said, self.answers, self.ended = [], iter(["READY", *answers]), False
        self.stdin = self
        self.stdout = self._lines()

    def write(self, line):
        if self.ended:
            raise BrokenPipeError()
        self.said.append(line)

    def flush(self):
        pass

    def _lines(self):
        for a in self.answers:
            if a == "GONE":
                self.ended = True
                return
            yield a + "\n"
        self.ended = True

    def poll(self):
        return 1 if self.ended else None

    def terminate(self):
        self.ended = True


def _speaker(*voices):
    """An engine whose programs are these, in this order; and the scripts it started."""
    started, left = [], list(voices)

    def start(command, **k):
        started.append((command[-1], k["env"]))
        return left.pop(0)
    return started, mock.patch.object(tts_engine.subprocess, "Popen", side_effect=start)


@pytest.mark.parametrize("text", NASTY)
def test_the_speaker_that_stays_gets_the_text_as_data(text):
    import base64
    voice = _Voice(["DONE", "DONE"])
    started, popen = _speaker(voice)
    with popen:
        e = _engine()
        e.speak(text)
        e.speak("Okay.")
    assert [s for s, _ in started] == [tts_engine._STAY]  # one program for both
    line = voice.said[0]
    assert line.endswith("\n") and line.count("\n") == 1 and re.fullmatch(r"-?\d+\|\d+\|[A-Za-z0-9+/=]*\n", line)
    assert base64.b64decode(line.split("|")[2]).decode() == text and "JARVIS_SAY" not in started[0][1]


def test_when_the_speaker_fails_or_dies_the_text_is_still_said():
    for first in ("FAILED", "GONE"):
        once = mock.Mock(**{"poll.return_value": 0})
        started, popen = _speaker(_Voice([first]), once, _Voice(["DONE"]))
        with popen:
            e = _engine()
            e.speak("Bed 4 may go home.")
            assert [s for s, _ in started] == [tts_engine._STAY, tts_engine._SAY] and started[1][1]["JARVIS_SAY"] == "Bed 4 may go home."


def test_no_powershell_at_all_does_not_stop_jarvis():
    with mock.patch.object(tts_engine.subprocess, "Popen", side_effect=FileNotFoundError("powershell")):
        e = _engine()
        e.get_ready()
        assert e.speak("Okay.") is True and not e.is_speaking()


def test_stopped_speech_is_not_said_again():
    voice = _Voice([])
    started, popen = _speaker(voice)
    with popen:
        e = _engine()
        real = e._speaker.say
        with mock.patch.object(e._speaker, "say", side_effect=lambda *a: (e.stop(), real(*a))[1]):
            e.speak("a long answer")
    assert [s for s, _ in started] == [tts_engine._STAY]


def test_stopped_before_the_first_word_says_nothing():
    started, popen = _speaker(_Voice([]))
    with popen:
        e = _engine()
        e._interrupt.set()
        e._speak_sapi("a long answer")
    assert started == []


def test_a_sound_file_name_is_not_code_either():
    done = mock.Mock(**{"poll.return_value": 0})
    with mock.patch.object(tts_engine.subprocess, "Popen", return_value=done) as popen:
        _engine()._play_audio('x"; calc; ".wav')
    assert popen.call_args.args[0][-1] == tts_engine._PLAY
    assert popen.call_args.kwargs["env"]["JARVIS_WAV"] == 'x"; calc; ".wav'


def test_no_script_is_built_from_text():
    source = open(tts_engine.__file__, encoding="utf-8").read()
    assert "f'''" not in source and 'f"""' not in source and "-Command\", f" not in source


def _toast(text):
    shown = {}

    class Notification:
        def __init__(self, **k):
            shown.update(k)
            self.tag = k["title"]

        def set_audio(self, *a, **k):
            pass

        def add_actions(self, *a, **k):
            pass

        def show(self):
            shown["tag"] = self.tag
    fake = types.SimpleNamespace(Notification=Notification, audio=types.SimpleNamespace(Default=1))
    with mock.patch.dict(sys.modules, {"winotify": fake}):
        alert_module.Alert(text)
    return shown


@pytest.mark.parametrize("text", NASTY)
def test_a_notification_cannot_run_anything(text):
    # winotify writes the title into @"..."@, where only $ and ` are special,
    # and "@ ends it only at the start of a line.
    shown = _toast(text)
    title = shown["title"]
    assert "\n" not in title and "\r" not in title
    assert "$" not in title.replace("``", "").replace("`$", "")
    assert re.fullmatch(r"jarvis-[0-9a-f]{12}", shown["tag"])  # it goes in ordinary quotes


def test_one_reminder_never_hides_another():
    # Review R1: a notification with the same tag replaces the old one.
    assert _toast("check the drip")["tag"] != _toast("give antibiotics bed 4")["tag"]
    assert _toast("check the drip")["tag"] != _toast("check the drip")["tag"]


def test_a_notification_cannot_leave_its_xml_block():
    assert "]]>" not in _toast("a ]]> <b/>")["title"]


on_windows = pytest.mark.skipif(sys.platform != "win32", reason="needs real PowerShell")


@on_windows
@pytest.mark.parametrize("make", ['$(New-Item -Path "{}")', '"; New-Item -Path "{}"; "', '\u201d; New-Item -Path "{}"; \u201c'])
def test_real_powershell_does_not_run_spoken_text(make, tmp_path):
    marker = tmp_path / "ran.txt"
    _engine().speak("the page is open: " + make.format(marker))
    assert not marker.exists()


@on_windows
def test_the_real_speaker_that_stays(tmp_path):
    """Real PowerShell, into a file, because a test machine has no sound device."""
    import time
    wav, marker = tmp_path / "v.wav", tmp_path / "ran.txt"
    s = tts_engine.Speaker()
    with mock.patch.dict(os.environ, {"JARVIS_WAV": str(wav)}):
        s.get_ready()
        assert s.say("Notepad is open.", 0, 100) and os.path.getsize(wav) > 10000
        first = s._process
        for text in (f'$(New-Item -Path "{marker}")', f'"; New-Item -Path "{marker}"; "', f"x|y|z\nNew-Item -Path '{marker}'", *NASTY):
            assert s.say(text, 0, 100), text
        assert not marker.exists() and s._process is first
        began = time.perf_counter()
        assert s.say("Okay.", 0, 100)
        print(f"RESULT a short answer once it is ready: {time.perf_counter() - began:.2f} s")
        s.stop()
        first.wait(10)
        assert s.say("Okay.", 0, 100) and s._process is not first
    s._process.stdin.close()  # JARVIS is gone: the speaker goes too
    assert s._process.wait(15) == 0


@on_windows
def test_the_old_way_did_run_it(tmp_path):
    # So the test above is known to be able to fail.
    marker = tmp_path / "ran.txt"
    subprocess.run(["powershell", "-NoProfile", "-Command", f'$x = "a $(New-Item -Path \'{marker}\')"'],
                   capture_output=True, timeout=60)
    assert marker.exists()


@on_windows
@pytest.mark.parametrize("text", NASTY)
def test_real_powershell_gets_the_text_exactly(text, tmp_path):
    out = tmp_path / "said.txt"
    script = "[IO.File]::WriteAllText($env:JARVIS_OUT, $env:JARVIS_SAY, (New-Object Text.UTF8Encoding $false))"
    p = tts_engine._powershell(script, JARVIS_SAY=text, JARVIS_OUT=out)
    p.communicate(timeout=60)
    assert out.read_text(encoding="utf-8").replace("\r\n", "\n") == text


def _notification_script(text, plain):
    """winotify's own script for this text, not run yet."""
    import winotify
    scripts = []
    with mock.patch.object(winotify, "_run_ps", side_effect=lambda **k: scripts.append(k["command"])), \
            mock.patch.object(alert_module, "_plain", side_effect=plain):
        alert_module.Alert(text)
    return scripts[0]


def _run(script):
    return subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, timeout=90)


@on_windows
@pytest.mark.parametrize("make", ['$(New-Item -Path "{}")', '"; New-Item -Path "{}"; "', '`$(New-Item -Path "{}")',
                                  '"@\nNew-Item -Path "{}"\n$x = @"'])
def test_the_real_notification_library_does_not_run_the_text(make, tmp_path):
    marker = tmp_path / "ran.txt"
    _run(_notification_script("reminder: " + make.format(marker), alert_module._plain))
    assert not marker.exists()


@on_windows
def test_without_the_cleaning_the_notification_would_run_it(tmp_path):
    # Review S3: so the test above is known to be able to fail.
    marker = tmp_path / "ran.txt"
    _run(_notification_script(f'reminder: $(New-Item -Path "{marker}")', str))
    assert marker.exists()


@on_windows
def test_the_real_voice_script_runs_to_the_end(tmp_path):
    # Without a sound device the voice goes to a file instead.
    wav = tmp_path / "v.wav"
    script = tts_engine._SAY.replace("$synth.Speak(", "$synth.SetOutputToWaveFile($env:JARVIS_WAV)\n$synth.Speak(")
    p = tts_engine._powershell(script, JARVIS_SAY="Notepad is open.", JARVIS_RATE=0, JARVIS_VOLUME=100, JARVIS_WAV=wav)
    _, err = p.communicate(timeout=90)
    assert p.returncode == 0, err.decode(errors="replace")[:500]
    assert os.path.getsize(wav) > 10000
