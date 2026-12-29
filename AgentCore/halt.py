"""Stop at any moment: one key (Escape) or one word ("stop") ends what JARVIS is doing.

While JARVIS thinks, speaks or acts, the Escape key is looked at 25 times a second and a
small ear listens for "stop" (WakeService/stop_ear.py). Everything that types, clicks or
opens calls check() first, and waits with sleep(); after a stop both raise Stopped, so
the next key press never comes. What was done before is not undone, and JARVIS says so.
"""
from __future__ import annotations

import contextvars
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable, Iterable, Iterator, List, Optional

#: For a single action. A message to somebody has its own words (AgentCore/ui_executor.py).
STOPPED = "You told me to stop, so I stopped. It may be half done, please have a look."
STOPPED_MESSAGE = "You told me to stop, so I stopped. I can't tell whether the message went out, please look before trying again."
#: Told before anything began.
NOT_BEGUN = "Okay, I haven't done anything."
SENTENCES = (STOPPED, STOPPED_MESSAGE, NOT_BEGUN)
LOOK_EVERY = 0.04  # seconds
_ESCAPE = 0x1B


class Stopped(BaseException):
    """Not an Exception on purpose: connectors catch those and would go on with the next key."""


_told, _lock, _key_lock = threading.Event(), threading.RLock(), threading.Lock()
_work = 0          # jobs running now, one inside the other
_busy = False      # thinking, speaking or acting: the microphone is free for "stop"
_awake = threading.Event()  # the key is being looked at
_quiet: List[Callable[[], None]] = []
_ear = None
_sign: Optional["Sign"] = None
_watcher: Optional[threading.Thread] = None


def tell(by: str = "") -> None:
    """Stop now. Safe from any thread."""
    first = not _told.is_set()
    _told.set()
    if first:
        print(f"[Stop] told to stop{' by ' + by if by else ''}")
    for hush in list(_quiet):
        try:
            hush()
        except Exception as e:
            print(f"[Stop] {type(e).__name__}")


def asked() -> bool:
    return _told.is_set()


def check() -> None:
    if _told.is_set():
        raise Stopped()


def sleep(seconds: float) -> None:
    """Like time.sleep, but a stop ends it."""
    if _told.wait(max(0.0, seconds)):
        raise Stopped()


def forget() -> None:
    """A new order: the last stop is over."""
    _told.clear()


def key_down(meaning: int = 0x8001) -> bool:
    """Escape, held or tapped since the last look (0x8000: held right now). JARVIS's own
    Escape doesn't count."""
    with _key_lock:
        return _escape(meaning)


def _escape(meaning: int = 0x8001) -> bool:
    try:
        import ctypes
        return bool(ctypes.windll.user32.GetAsyncKeyState(_ESCAPE) & meaning)
    except Exception:  # not Windows
        return False


class own_escape:
    """Around an Escape that JARVIS itself presses (it clears the calculator with it)."""

    def __enter__(self):
        _key_lock.acquire()

    def __exit__(self, *_):
        try:
            # Windows remembers the tap until somebody asks, and hands it on a moment later.
            # All that before the watcher may look again: JARVIS stopped itself here once.
            end, calm = time.monotonic() + 0.5, 0
            while calm < 3 and time.monotonic() < end:
                calm = 0 if _escape() else calm + 1
                time.sleep(0.01)
        finally:
            _key_lock.release()


def _look() -> None:
    while True:
        _awake.wait()
        key_down()  # an Escape from before this work began isn't for JARVIS
        while _awake.is_set():
            time.sleep(LOOK_EVERY)
            if _awake.is_set() and key_down():
                tell("the Escape key")
                while _awake.is_set() and key_down(0x8000):  # held: what JARVIS says now isn't cut off again
                    time.sleep(LOOK_EVERY)


def _arrange() -> None:
    """Key, ear and sign follow what JARVIS is doing. Call with _lock held."""
    on = _work > 0 or _busy
    (_awake.set if on else _awake.clear)()
    if _sign is not None:
        _sign.show(on)
    if _ear is not None:
        (_ear.start if _busy else _ear.stop)()


def busy(now: bool) -> None:
    """True while JARVIS thinks, speaks or acts; False while it listens or sleeps."""
    global _busy
    with _lock:
        _busy = bool(now)
        _arrange()


def at_work() -> bool:
    """Is there anything that a stop would end?"""
    return _busy or _work > 0


class job:
    """Around work that listens in between (a plan asks questions) or that nobody at the PC
    ordered (the phone, a schedule): Escape works all the way through."""

    def __init__(self, new: bool = False):
        self._new = new

    def __enter__(self):
        global _work
        with _lock:
            if self._new and not _work:
                forget()
            _work += 1
            _arrange()

    def __exit__(self, *_):
        global _work
        with _lock:
            _work -= 1
            _arrange()


class sign:
    """Another line on the screen for a while, instead of "JARVIS is working"."""

    def __init__(self, text: str):
        self._text = text

    def __enter__(self):
        if _sign is not None:
            _sign.say(self._text)

    def __exit__(self, *_):
        if _sign is not None:
            _sign.say("")


def unless_told(do: Callable, *args, **kwargs):
    """For look-ups and thinking, which only read: runs `do` beside us and leaves it alone
    after a stop. Never for something that changes anything: it would go on unseen."""
    out: queue.Queue = queue.Queue()

    def run():
        try:
            out.put((True, do(*args, **kwargs)))
        except BaseException as e:
            out.put((False, e))
    context = contextvars.copy_context()
    threading.Thread(target=context.run, args=(run,), name="jarvis-looking-up", daemon=True).start()
    while True:
        check()
        try:
            fine, got = out.get(timeout=0.05)
        except queue.Empty:
            continue
        if fine:
            return got
        raise got


def pieces(stream: Iterable[str]) -> Iterator[str]:
    """The pieces of an answer as they come. Ends quietly at a stop, also while waiting for the first one."""
    out: queue.Queue = queue.Queue()
    end, left = object(), threading.Event()

    def run():
        try:
            for piece in stream:
                if left.is_set():
                    break
                out.put(piece)
            out.put(end)
        except BaseException as e:
            out.put(e)
        finally:
            close = getattr(stream, "close", None)
            if left.is_set() and close:
                close()  # the model stops writing
    threading.Thread(target=contextvars.copy_context().run, args=(run,), name="jarvis-thinking", daemon=True).start()
    try:
        while not asked():
            try:
                piece = out.get(timeout=0.05)
            except queue.Empty:
                continue
            if piece is end:
                return
            if isinstance(piece, BaseException):
                raise piece
            yield piece
    finally:
        left.set()


class Sign:
    """The small line at the top of the screen while JARVIS works. Its own program, so it
    can neither slow JARVIS down nor take the keyboard; it ends when JARVIS does."""

    def __init__(self):
        self._process: Optional[subprocess.Popen] = None
        self._shown = False

    def start(self) -> None:
        self._process = subprocess.Popen(
            [sys.executable, "-I", str(Path(__file__).with_name("working_sign.py"))], stdin=subprocess.PIPE, text=True,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def show(self, on: bool) -> None:
        if self._process is None or on == self._shown:
            return
        self._shown = on
        try:
            self._process.stdin.write("on\n" if on else "off\n")
            self._process.stdin.flush()
        except (OSError, ValueError) as e:  # the sign is gone; JARVIS works on
            print(f"[Stop] no sign: {type(e).__name__}")
            self._process = None

    def say(self, text: str) -> None:
        """Other words, or "" for the usual ones."""
        if self._process is not None:
            try:
                self._process.stdin.write("text " + " ".join(text.split()) + "\n")
                self._process.stdin.flush()
            except (OSError, ValueError):
                self._process = None

    def close(self) -> None:
        process, self._process = self._process, None
        if process is not None:
            try:
                process.stdin.close()
                process.wait(2)
            except Exception:
                process.terminate()


def get_ready(hush: Callable[[], None], model=None, sign: bool = True) -> None:
    """Once, when JARVIS starts. `hush` makes the voice stop."""
    global _ear, _sign, _watcher
    if hush not in _quiet:
        _quiet.append(hush)
    if _watcher is None:
        _watcher = threading.Thread(target=_look, name="jarvis-stop-key", daemon=True)
        _watcher.start()
    if model is not None and word_is_on():
        try:
            from WakeService.stop_ear import StopEar
            _ear = StopEar(model, lambda: tell("voice"))
        except Exception as e:
            print(f"[Stop] the word doesn't work here ({type(e).__name__}); the Escape key does")
    if sign and _sign is None and sys.platform == "win32":
        try:
            _sign = Sign()
            _sign.start()
        except OSError as e:
            print(f"[Stop] no sign: {type(e).__name__}")
            _sign = None


def close() -> None:
    global _ear, _sign
    with _lock:
        _awake.clear()
        ear, sign, _ear, _sign = _ear, _sign, None, None
    if ear is not None:
        ear.stop()
    if sign is not None:
        sign.close()


def word_is_on(flag_file=None) -> bool:
    """feature_flags/stop_word.yaml. Only a written "false" turns the word off."""
    try:
        import yaml
        path = Path(flag_file or Path(__file__).resolve().parent.parent / "feature_flags" / "stop_word.yaml")
        return (yaml.safe_load(path.read_text(encoding="utf-8")) or {}).get("enabled") is not False
    except Exception:
        return True


def spoken_now(text: str) -> None:
    """What JARVIS is about to say: its own "stop" from the loudspeaker isn't an order."""
    if _ear is not None:
        _ear.jarvis_says(text)
