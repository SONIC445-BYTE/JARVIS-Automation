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
    with mock.patch.object(tts_engine.subprocess, "Popen", return_value=done) as popen:
        _engine().speak(text)
    command, env = popen.call_args.args[0], popen.call_args.kwargs["env"]
    assert command == ["powershell", "-NoProfile", "-NonInteractive", "-Command", tts_engine._SAY]
    assert env["JARVIS_SAY"] == text
    assert not popen.call_args.kwargs.get("shell")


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
