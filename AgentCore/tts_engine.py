"""
TTS Engine - Offline Text-to-Speech
=====================================
Piper TTS primary, Windows SAPI fallback.

Sprint 6: Conversational Intelligence
"""

import base64
import os
import time
import subprocess
import tempfile
from typing import Optional, Callable
from pathlib import Path
from threading import Thread, Event, Lock
from dataclasses import dataclass


# The scripts are fixed. What JARVIS says is NEVER part of them: it holds page
# titles, video titles and button names that strangers write, and PowerShell runs
# anything like $(...) inside a script (review C1: until 22 Dec 2026 a web page's
# title could run a command here). The text goes in an environment variable,
# which PowerShell reads as plain data.
_SAY = """
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$synth.Rate = [int]$env:JARVIS_RATE
$synth.Volume = [int]$env:JARVIS_VOLUME
$synth.Speak($env:JARVIS_SAY)
"""
# The same, but it stays ready for the next answer. Starting PowerShell for each answer
# took 0.3 to 0.9 s (measured on Windows, tools/voice_out). One line in: rate, loudness and
# the text as Base64, so it is still data and never a script. One line out when it has been
# said. The sound device is looked up each time, for a headset plugged in later. When
# JARVIS ends, its end of the pipe closes and the loop ends too.
_STAY = """
Add-Type -AssemblyName System.Speech
$synth = New-Object System.Speech.Synthesis.SpeechSynthesizer
$utf8 = New-Object System.Text.UTF8Encoding $false
[Console]::Out.WriteLine('READY')
while ($null -ne ($line = [Console]::In.ReadLine())) {
    try {
        $part = $line.Split('|')
        if ($env:JARVIS_WAV) { $synth.SetOutputToWaveFile($env:JARVIS_WAV) } else { $synth.SetOutputToDefaultAudioDevice() }
        $synth.Rate = [int]$part[0]
        $synth.Volume = [int]$part[1]
        $synth.Speak($utf8.GetString([Convert]::FromBase64String($part[2])))
        if ($env:JARVIS_WAV) { $synth.SetOutputToNull() }
        [Console]::Out.WriteLine('DONE')
    } catch { [Console]::Out.WriteLine('FAILED') }
}
"""
_PLAY = "(New-Object Media.SoundPlayer $env:JARVIS_WAV).PlaySync()"


def _powershell(script: str, _stay: bool = False, **values) -> subprocess.Popen:
    """Start one of the fixed scripts above, with its data as variables."""
    pipes = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="ascii", errors="replace", bufsize=1) if _stay else dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return subprocess.Popen(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        env={**os.environ, **{k: str(v) for k, v in values.items()}},
        **pipes,
    )


class Speaker:
    """One Windows voice that stays ready. `say` is True only when it said the text."""

    def __init__(self):
        self._process: Optional[subprocess.Popen] = None
        self._lock = Lock()  # one text at a time: the answers come back in order

    def get_ready(self) -> None:
        """Started before it is needed, so the first answer is quick too."""
        with self._lock:
            self._start()

    def _start(self) -> subprocess.Popen:
        if self._process is None or self._process.poll() is not None:
            self._process = _powershell(_STAY, _stay=True)
        return self._process

    def say(self, text: str, rate: int, volume: int) -> bool:
        with self._lock:
            try:
                p = self._start()
                p.stdin.write(f"{rate}|{volume}|{base64.b64encode(text.encode('utf-8', 'replace')).decode()}\n")
                p.stdin.flush()
                for line in p.stdout:  # ends when the process does
                    if line.strip() in ("DONE", "FAILED"):
                        return line.strip() == "DONE"
            except (OSError, ValueError) as e:
                print(f"[TTSEngine] Speaker: {type(e).__name__}")
            self._process = None  # it broke off: a fresh one next time
            return False

    def stop(self) -> None:
        """Quiet at once. The next text starts a new one."""
        p = self._process
        if p is not None:
            try:
                p.terminate()
            except OSError:
                pass


@dataclass
class TTSConfig:
    """TTS configuration."""
    voice: str = "en_US-lessac-medium"  # Piper voice
    rate: float = 1.0
    volume: float = 1.0


class TTSEngine:
    """
    Offline text-to-speech.
    
    Priority:
    1. Piper TTS (best quality, offline)
    2. Windows SAPI (fallback, always available)
    
    Features:
    - Async playback
    - Interruption
    - Queue management
    """
    
    def __init__(self, config: TTSConfig = None):
        self.config = config or TTSConfig()
        
        self._speaking = Event()
        self._interrupt = Event()
        self._speaker = Speaker()
        self._current_process: Optional[subprocess.Popen] = None
        
        # Check available backends
        self._piper_available = self._check_piper()
        self._backend = "piper" if self._piper_available else "sapi"
        
        print(f"[TTSEngine] Backend: {self._backend}")

    def get_ready(self) -> None:
        if self._backend == "sapi":
            Thread(target=self._warm, daemon=True).start()

    def _warm(self) -> None:
        try:
            self._speaker.get_ready()
        except OSError as e:
            print(f"[TTSEngine] Speaker: {type(e).__name__}")

    def _check_piper(self) -> bool:
        """Check if Piper TTS is available."""
        try:
            result = subprocess.run(
                ["piper", "--help"],
                capture_output=True,
                timeout=5
            )
            return result.returncode == 0
        except (FileNotFoundError, subprocess.TimeoutExpired):
            return False
    
    def speak(self, text: str, blocking: bool = True) -> bool:
        """
        Speak text.
        
        Args:
            text: Text to speak
            blocking: Wait for completion
            
        Returns:
            True if started successfully
        """
        if not text.strip():
            return False
        
        self._interrupt.clear()
        self._speaking.set()
        
        if blocking:
            self._speak_internal(text)
            return True
        else:
            thread = Thread(target=self._speak_internal, args=(text,))
            thread.daemon = True
            thread.start()
            return True
    
    def _speak_internal(self, text: str):
        """Internal speak implementation."""
        try:
            if self._backend == "piper":
                self._speak_piper(text)
            else:
                self._speak_sapi(text)
        finally:
            self._speaking.clear()
    
    def _speak_piper(self, text: str):
        """Speak using Piper TTS."""
        try:
            # Create temp file for audio
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as f:
                wav_path = f.name
            
            # Generate audio
            process = subprocess.Popen(
                ["piper", "--model", self.config.voice, "--output_file", wav_path],
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE
            )
            
            process.communicate(input=text.encode(), timeout=30)
            
            if self._interrupt.is_set():
                return
            
            # Play audio
            if os.path.exists(wav_path):
                self._play_audio(wav_path)
                os.unlink(wav_path)
                
        except Exception as e:
            print(f"[TTSEngine] Piper error: {e}")
            # Fallback to SAPI
            self._speak_sapi(text)
    
    def _speak_sapi(self, text: str):
        """Speak using Windows SAPI."""
        if self._interrupt.is_set():  # stopped before the first word
            return
        text = text.replace("\0", " ")[:20000]
        rate, volume = int((self.config.rate - 1) * 5), int(self.config.volume * 100)
        if self._speaker.say(text, rate, volume) or self._interrupt.is_set():
            return
        try:  # the old way, one program for one text
            self._current_process = _powershell(_SAY, JARVIS_SAY=text, JARVIS_RATE=rate, JARVIS_VOLUME=volume)
            
            # Wait with interrupt check
            while self._current_process.poll() is None:
                if self._interrupt.is_set():
                    self._current_process.terminate()
                    return
                time.sleep(0.1)
                
        except Exception as e:
            print(f"[TTSEngine] SAPI error: {e}")
    
    def _play_audio(self, path: str):
        """Play audio file."""
        try:
            self._current_process = _powershell(_PLAY, JARVIS_WAV=path)
            
            while self._current_process.poll() is None:
                if self._interrupt.is_set():
                    self._current_process.terminate()
                    return
                time.sleep(0.1)
                
        except Exception as e:
            print(f"[TTSEngine] Audio playback error: {e}")
    
    def stop(self):
        """Stop current speech."""
        self._interrupt.set()
        self._speaker.stop()
        self.get_ready()  # the next sentence shouldn't wait for a new voice
        
        if self._current_process:
            try:
                self._current_process.terminate()
            except:
                pass
    
    def is_speaking(self) -> bool:
        """Check if currently speaking."""
        return self._speaking.is_set()
    
    def wait(self, timeout: float = None) -> bool:
        """Wait for speech to complete."""
        return self._speaking.wait(timeout)
    
    # Convenience methods
    
    def greet(self):
        """Speak greeting."""
        self.speak("Yes?", blocking=False)
    
    def confirm(self, action: str = None):
        """Speak confirmation."""
        text = f"Done. {action}" if action else "Done."
        self.speak(text, blocking=False)
    
    def error(self, message: str = None):
        """Speak error."""
        text = message or "I encountered an issue."
        self.speak(text, blocking=False)
    
    def ask(self, question: str):
        """Speak question and wait."""
        self.speak(question, blocking=True)


def test_tts_engine():
    """Test TTS engine."""
    print("TTS Engine Test")
    print("=" * 50)
    
    tts = TTSEngine()
    
    print(f"Backend: {tts._backend}")
    
    # Test speech
    print("Speaking...")
    tts.speak("Hello, I am JARVIS. How can I help you today?")
    
    print("Test complete")


if __name__ == "__main__":
    test_tts_engine()
