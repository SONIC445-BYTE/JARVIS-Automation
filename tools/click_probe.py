"""Which way of noticing a mouse click works on this Windows? (probe, not part of JARVIS)"""
import ctypes, subprocess, sys, threading, time
from ctypes import wintypes
user, kernel = ctypes.windll.user32, ctypes.windll.kernel32
from pywinauto import mouse
sys.path.insert(0, ".")
from platform_adapters import any_app as ui

P = lambda *a: print("PROBE|", *a, flush=True)
P("admin", ctypes.windll.shell32.IsUserAnAdmin(), "swapped", user.GetSystemMetrics(23), "size", user.GetSystemMetrics(0), user.GetSystemMetrics(1))
seen, hooked, stop = {}, [], threading.Event()


def sampler():
    while not stop.is_set():
        for k in (1, 2):
            v = user.GetAsyncKeyState(k) & 0xFFFF
            if v:
                seen[(k, v)] = seen.get((k, v), 0) + 1
        time.sleep(0.005)


class MS(ctypes.Structure):
    _fields_ = [("pt", wintypes.POINT), ("data", wintypes.DWORD), ("flags", wintypes.DWORD), ("time", wintypes.DWORD), ("extra", ctypes.c_size_t)]


PROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
user.CallNextHookEx.argtypes = [ctypes.c_void_p, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM]
user.CallNextHookEx.restype = ctypes.c_ssize_t
user.SetWindowsHookExW.argtypes = [ctypes.c_int, PROC, ctypes.c_void_p, wintypes.DWORD]
user.SetWindowsHookExW.restype = ctypes.c_void_p


@PROC
def on(code, w, l):
    if code == 0 and w in (0x201, 0x202, 0x204):
        m = ctypes.cast(l, ctypes.POINTER(MS))[0]
        hooked.append((hex(w), m.pt.x, m.pt.y, m.flags))
    return user.CallNextHookEx(None, code, w, l)


def hook():
    h = user.SetWindowsHookExW(14, on, None, 0)
    P("hook", bool(h), kernel.GetLastError())
    msg = wintypes.MSG()
    while not stop.is_set():
        while user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            pass
        time.sleep(0.005)


threading.Thread(target=sampler, daemon=True).start()
threading.Thread(target=hook, daemon=True).start()
time.sleep(1)


def held(x, y):
    mouse.press(coords=(x, y)); time.sleep(0.1); mouse.release(coords=(x, y))


def raw(x, y):
    user.SetCursorPos(x, y); time.sleep(0.05); user.mouse_event(2, 0, 0, 0, 0); time.sleep(0.08); user.mouse_event(4, 0, 0, 0, 0)


for app, start, button in (("Notepad", ["notepad.exe"], "File"), ("Registry Editor", ["regedit.exe"], "View")):
    subprocess.Popen(start)
    w = None
    for _ in range(20):
        time.sleep(1)
        w, why = ui.find_window(app)
        if w is not None:
            break
    if w is None:
        P(app, why); continue
    time.sleep(3)
    for name, how in (("pywinauto", lambda x, y: mouse.click(coords=(x, y))), ("held", held), ("raw", raw)):
        try:
            w.set_focus()
            t, why = ui.aim(app, button, ui.PRESSABLE)
            if t is None:
                P(app, name, why); continue
            m = t.control.rectangle().mid_point()
            seen.clear(); hooked.clear()
            before = len(w.descendants())
            how(m.x, m.y)
            time.sleep(0.7)
            p = wintypes.POINT(); user.GetCursorPos(ctypes.byref(p))
            P(app, name, "at", (m.x, m.y), "pointer", (p.x, p.y), "keystate", dict(seen), "hook", list(hooked), "controls", before, len(w.descendants()))
            w.type_keys("{ESC}{ESC}")
        except Exception as e:
            P(app, name, type(e).__name__, e)
stop.set()
