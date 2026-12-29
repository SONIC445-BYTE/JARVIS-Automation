"""Take control: the owner sees one browser window of the PC on the phone and taps in it, for
what a website wants from a person ("I'm not a robot", a sign-in). JARVIS never does these
itself.

Only a browser window, only the one in front, and only while the picture he tapped on is
still that window. Its words are read first, and again every ten seconds: a page that looks
like a patient's, or that can't be read, is not shown. What he types is never written down. A line on the PC's screen says so the whole time; Escape at the PC ends it, and it
ends by itself after three quiet minutes or ten in all.
"""
from __future__ import annotations

import io
import threading
import time
from typing import Callable, Dict, Optional, Tuple

from AgentCore import halt, stays_here

BROWSERS = {"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe", "chromium.exe"}
QUIET, LONGEST, EVERY = 180, 600, 0.5
READ_AGAIN, READ_WITHIN = 10, 8  # seconds
KEYS = {"enter": 0x0D, "tab": 0x09, "backspace": 0x08, "esc": 0x1B, "pagedown": 0x22, "pageup": 0x21}
NOT_A_BROWSER = "Only a browser window can be controlled from the phone. Bring it to the front at the PC, or ask JARVIS to open the browser."
UNREADABLE = "I can't read this window, so I can't tell whether it is about a patient. It stays on the PC."
PATIENT = "This window seems to be about a patient, so it stays on the PC."


class Screen:
    """The real PC. Replaced in the tests."""

    def front(self) -> Tuple[int, str, str, Tuple[int, int, int, int]]:
        """(window, program, title, (left, top, right, bottom)) of the window in front."""
        import ctypes
        from ctypes import wintypes as w
        user, kernel = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
        user.GetForegroundWindow.restype = w.HWND
        window = user.GetForegroundWindow()
        if not window:
            return 0, "", "", (0, 0, 0, 0)
        title = ctypes.create_unicode_buffer(500)
        user.GetWindowTextW(w.HWND(window), title, 500)
        pid, name, size = w.DWORD(), ctypes.create_unicode_buffer(1000), w.DWORD(1000)
        user.GetWindowThreadProcessId(w.HWND(window), ctypes.byref(pid))
        kernel.OpenProcess.restype = w.HANDLE
        process = kernel.OpenProcess(0x1000, False, pid)
        if process:
            kernel.QueryFullProcessImageNameW(w.HANDLE(process), 0, name, ctypes.byref(size))
            kernel.CloseHandle(w.HANDLE(process))
        box = w.RECT()
        if ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(w.HWND(window), 9, ctypes.byref(box), ctypes.sizeof(box)):
            user.GetWindowRect(w.HWND(window), ctypes.byref(box))
        return window, name.value.rsplit("\\", 1)[-1].lower(), title.value, (box.left, box.top, box.right, box.bottom)

    def words(self, window: int) -> str:
        """What a screen reader would find in the window."""
        import ctypes
        ctypes.WinDLL("ole32").CoInitializeEx(None, 0)  # each thread on its own
        from pywinauto import Desktop
        found = Desktop(backend="uia").window(handle=window).descendants()
        return "\n".join(dict.fromkeys(e.element_info.name for e in found[:1500] if e.element_info.name))

    def picture(self, box) -> bytes:
        import mss
        from PIL import Image
        with mss.mss() as m:
            whole = m.monitors[0]
            left, top = max(box[0], whole["left"]), max(box[1], whole["top"])
            shot = m.grab({"left": left, "top": top, "width": min(box[2], whole["left"] + whole["width"]) - left, "height": min(box[3], whole["top"] + whole["height"]) - top})
            im = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        im.thumbnail((1280, 1280))
        out = io.BytesIO()
        im.save(out, "JPEG", quality=62)
        return out.getvalue()

    def tap(self, x: int, y: int, right: bool) -> None:
        import pyautogui
        pyautogui.click(x, y, button="right" if right else "left")

    def scroll(self, x: int, y: int, steps: int) -> None:
        import pyautogui
        pyautogui.moveTo(x, y)
        pyautogui.scroll(120 * steps)

    def key(self, name: str) -> None:
        if name == "esc":
            with halt.own_escape():
                self._send([(KEYS[name], 0, 0), (KEYS[name], 0, 2)])
        else:
            self._send([(KEYS[name], 0, 0), (KEYS[name], 0, 2)])

    def write(self, text: str) -> None:
        units = text.encode("utf-16-le")  # each half of a rare letter on its own, as Windows wants it
        self._send([(0, int.from_bytes(units[i:i + 2], "little"), 4 | up) for i in range(0, len(units), 2) for up in (0, 2)])

    @staticmethod
    def _send(presses) -> None:
        import ctypes
        from ctypes import wintypes as w

        class Key(ctypes.Structure):
            _fields_ = [("code", w.WORD), ("scan", w.WORD), ("flags", w.DWORD), ("time", w.DWORD), ("extra", ctypes.c_size_t)]

        class Union(ctypes.Union):
            _fields_ = [("key", Key), ("room", ctypes.c_byte * 32)]

        class Input(ctypes.Structure):
            _fields_ = [("kind", w.DWORD), ("what", Union)]
        all_ = (Input * len(presses))(*[Input(1, Union(key=Key(*p, 0, 0))) for p in presses])
        ctypes.WinDLL("user32").SendInput(len(presses), all_, ctypes.sizeof(Input))


class Control:
    def __init__(self, send: Callable[[Dict], bool], picture: Callable[[bytes, Dict], None], record: Callable[[str, str, bool], None],
                 free: Callable[[], bool] = lambda: True, screen: Optional[Screen] = None, now=time.time):
        self._send, self._picture, self._record, self._free, self._screen, self._now = send, picture, record, free, screen or Screen(), now
        self._on = threading.Event()
        self._lock = threading.Lock()
        self._seen = (0, (0, 0, 0, 0))  # the window of the last picture he got
        self._last = self._begun = 0.0
        self._read = (0, "", "", 0.0)   # window, title, why it is held back, when it was read

    @property
    def on(self) -> bool:
        return self._on.is_set()

    def heard(self, m: Dict) -> None:
        if m.get("control") == "start":
            if not self.on:
                self._start()
        elif m.get("control") == "end":
            self.end("handed back")
        elif self.on and any(k in m for k in ("tap", "scroll", "type", "key")):
            self._act(m)

    def _start(self) -> None:
        if not self._free():
            self._send({"picture": {"held": "JARVIS is working right now. Stop it first, or wait until it has finished."}})
            return
        self._record("control", "the owner took control from the paired phone", True)
        self._last = self._begun = self._now()
        self._seen, self._read = (0, (0, 0, 0, 0)), (0, "", "", 0.0)
        self._on.set()
        threading.Thread(target=self._reads, name="jarvis-phone-reads", daemon=True).start()
        threading.Thread(target=self._show, name="jarvis-phone-control", daemon=True).start()

    def end(self, why: str) -> None:
        if self.on:
            self._on.clear()
            self._record("control", f"ended: {why}", True)

    def _reads(self) -> None:
        """Reading a page can take a second; the pictures don't wait for the second look."""
        while self.on:
            try:
                window, program, title, _ = self._screen.front()
                if program in BROWSERS and (self._read[:2] != (window, title) or time.monotonic() - self._read[3] > READ_AGAIN):
                    words = self._screen.words(window)
                    held = UNREADABLE if not words.strip() else PATIENT if stays_here.a_record(f"{title}\n{words}") or stays_here.why_not(title, stays_here.SAID) else ""
                    self._read = (window, title, held, time.monotonic())
            except Exception as e:
                print(f"[Phone] the window can't be read: {type(e).__name__}")
                self._read = (window, title, UNREADABLE, time.monotonic())
            time.sleep(EVERY)

    def _held(self, window: int, program: str, title: str) -> Optional[str]:
        """Why this window isn't shown, "" if it is, None while it is being read."""
        if program not in BROWSERS:
            return NOT_A_BROWSER
        return self._read[2] if self._read[:2] == (window, title) else None

    def _show(self) -> None:
        before, since = None, time.monotonic()  # what was sent last; how long the page has been unread
        with halt.job(new=True), halt.sign("Your phone is controlling this window.  Press Esc to end it."):
            while self.on:
                if halt.asked():
                    self.end("Escape at the PC")
                    break
                if self._now() - self._last > QUIET or self._now() - self._begun > LONGEST:
                    self.end("time was up")
                    break
                try:
                    window, program, title, box = self._screen.front()
                    held = self._held(window, program, title)
                    if held is None and time.monotonic() - since > READ_WITHIN:
                        held = UNREADABLE
                    elif held is not None:
                        since = time.monotonic()
                    if held is None:
                        self._seen = (0, box)
                    elif held:
                        self._seen = (0, box)
                        if before != held:
                            self._send({"picture": {"held": held}})
                        before = held
                    else:
                        shot = self._screen.picture(box)
                        self._seen = (window, box)
                        if shot != before:
                            self._picture(shot, {"w": box[2] - box[0], "h": box[3] - box[1]})
                        before = shot
                except OSError:
                    self.end("the phone is gone")
                    break
                except Exception as e:
                    print(f"[Phone] no picture: {type(e).__name__}")
                    self.end("no picture")
                    break
                time.sleep(EVERY)
        self._send({"picture": {"held": "Control is over."}})

    def _act(self, m: Dict) -> None:
        with self._lock:
            window, program, title, box = self._screen.front()
            if self._held(window, program, title) != "" or (window, box) != self._seen or halt.asked():
                return  # another window came to the front: the next picture shows it
            self._last = self._now()
            if isinstance(m.get("tap"), list) and len(m["tap"]) == 2:
                x, y = (min(0.999, max(0.001, float(v))) for v in m["tap"])
                self._screen.tap(int(box[0] + x * (box[2] - box[0])), int(box[1] + y * (box[3] - box[1])), m.get("right") is True)
            elif isinstance(m.get("scroll"), (int, float)):
                self._screen.scroll((box[0] + box[2]) // 2, (box[1] + box[3]) // 2, max(-10, min(10, int(m["scroll"]))))
            elif isinstance(m.get("type"), str):
                self._screen.write(m["type"][:500])
            elif m.get("key") in KEYS:
                self._screen.key(m["key"])
