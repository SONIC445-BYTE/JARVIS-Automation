"""Take control: the owner sees one browser window of the PC on the phone and taps in it, for
what a website wants from a person ("I'm not a robot", a sign-in). JARVIS never does these
itself.

Only the page inside a browser window, never the bar above it (an address could open the
PC's files) and no "Open file" window; only the window in front, and only while the picture
he tapped on is still that window. The page's words are read first, and again every four
seconds: one that looks like a patient's, or that can't be read, is not shown. That is a
guess from words; it can miss a page. Text goes in only after a tap on the page, so that it
can't land somewhere else, and what he types is never written down. A line on the PC's screen says so the whole time; Escape at the PC ends it, and it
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
READ_AGAIN, READ_WITHIN = 4, 8  # seconds
_WINDOWS_OF_BROWSERS = {"Chrome_WidgetWin_1", "MozillaWindowClass"}  # not #32770, their windows for files
KEYS = {"enter": 0x0D, "backspace": 0x08, "esc": 0x1B, "pagedown": 0x22, "pageup": 0x21}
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
        title, kind = ctypes.create_unicode_buffer(500), ctypes.create_unicode_buffer(100)
        user.GetWindowTextW(w.HWND(window), title, 500)
        user.GetClassNameW(w.HWND(window), kind, 100)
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
        program = name.value.rsplit("\\", 1)[-1].lower()
        if program in BROWSERS and kind.value not in _WINDOWS_OF_BROWSERS:
            program = f"{program}: {kind.value}"
        return window, program, title.value, (box.left, box.top, box.right, box.bottom)

    def page(self, window: int) -> Tuple[str, Tuple[int, int, int, int]]:
        """What a screen reader would find in the window, and where the page itself is: the
        first "Document" of some size. A frame inside the page comes after it, and may be taller."""
        import ctypes
        ctypes.WinDLL("ole32").CoInitializeEx(None, 0)  # each thread on its own
        from pywinauto import Desktop
        found = [e.element_info for e in Desktop(backend="uia").window(handle=window).descendants()]
        r = next(e.rectangle for e in found if e.control_type == "Document" and e.rectangle.width() > 250 and e.rectangle.height() > 150)  # none: nothing is shown
        return "\n".join(dict.fromkeys(e.name for e in found if e.name)), (r.left, r.top, r.right, r.bottom)

    def types_into(self, page) -> bool:
        """Do keys go to the page now? The search box of a new tab hands them to the address bar."""
        import ctypes
        ctypes.WinDLL("ole32").CoInitializeEx(None, 0)
        from pywinauto.uia_defines import IUIA
        r = IUIA().iuia.GetFocusedElement().CurrentBoundingRectangle
        return r.bottom > page[1] + 2 and r.top < page[3] and r.left < page[2] and r.right > page[0]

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

    def tap(self, x: int, y: int) -> None:
        import pyautogui
        pyautogui.click(x, y)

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


_NOWHERE = (0, 0, 0, 0)
_UNREAD = ((0, "", _NOWHERE), "", _NOWHERE, 0.0)


class Control:
    def __init__(self, send: Callable[[Dict], bool], picture: Callable[[bytes, Dict], None], record: Callable[[str, str, bool], None],
                 free: Callable[[], bool] = lambda: True, screen: Optional[Screen] = None, now=time.time):
        self._send, self._picture, self._record, self._free, self._screen, self._now = send, picture, record, free, screen or Screen(), now
        self._on = threading.Event()
        self._lock = threading.Lock()
        self._seen = (0, _NOWHERE)      # the window of the last picture he got, and where its page is
        self._tapped = 0                # the window he tapped in last
        self._last = self._begun = 0.0
        self._read = _UNREAD            # (window, title, where it is), why it is held back, where its page is, when it was read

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
        self._seen, self._read, self._tapped = (0, _NOWHERE), _UNREAD, 0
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
            now = _UNREAD[0]
            try:
                window, program, title, box = self._screen.front()
                now = (window, title, box)
                if program in BROWSERS and (self._read[0] != now or time.monotonic() - self._read[3] > READ_AGAIN):
                    words, page = self._screen.page(window)
                    page = (max(page[0], box[0]), max(page[1], box[1]), min(page[2], box[2]), min(page[3], box[3]))
                    held = UNREADABLE if not words.strip() or page[0] >= page[2] or page[1] >= page[3] else \
                        PATIENT if stays_here.a_record(f"{title}\n{words}") or stays_here.why_not(title, stays_here.SAID) else ""
                    self._read = (now, held, page, time.monotonic())
            except Exception as e:
                print(f"[Phone] the window can't be read: {type(e).__name__}")
                self._read = (now, UNREADABLE, _NOWHERE, time.monotonic())
            time.sleep(EVERY)

    def _look(self) -> Tuple[int, Optional[str], Tuple[int, int, int, int]]:
        """The window in front, why it isn't shown ("" if it is, None while it is being read), and its page."""
        window, program, title, box = self._screen.front()
        if program not in BROWSERS:
            return window, NOT_A_BROWSER, _NOWHERE
        now, held, page, _ = self._read
        return (window, held, page) if now == (window, title, box) else (window, None, _NOWHERE)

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
                    window, held, page = self._look()
                    if held is not None:
                        since = time.monotonic()
                    elif time.monotonic() - since > READ_WITHIN:
                        held = UNREADABLE
                    if held == "":
                        shot = self._screen.picture(page)
                        self._seen = (window, page)
                        if shot != before:
                            self._picture(shot, {"w": page[2] - page[0], "h": page[3] - page[1]})
                        before = shot
                    else:
                        self._seen = (0, _NOWHERE)
                        if held and before != held:
                            self._send({"picture": {"held": held}})
                        before = held or before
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
            window, held, page = self._look()
            if held != "" or (window, page) != self._seen or halt.asked():
                return  # another window came to the front, or another page: the next picture shows it
            self._last = self._now()
            if isinstance(m.get("tap"), list) and len(m["tap"]) == 2:
                x, y = (min(0.999, max(0.001, float(v))) for v in m["tap"])
                self._tapped = window
                self._screen.tap(int(page[0] + x * (page[2] - page[0])), int(page[1] + y * (page[3] - page[1])))
            elif isinstance(m.get("scroll"), (int, float)):
                self._screen.scroll((page[0] + page[2]) // 2, (page[1] + page[3]) // 2, max(-10, min(10, int(m["scroll"]))))
            elif self._tapped != window or not self._screen.types_into(page):
                return
            elif isinstance(m.get("type"), str):
                self._screen.write(m["type"][:500])
            elif m.get("key") in KEYS:
                self._screen.key(m["key"])
