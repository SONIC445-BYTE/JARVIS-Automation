"""The line at the top of the screen while JARVIS works: "JARVIS is working. Escape stops it."

Started by AgentCore/halt.py as its own program; reads "on", "off" and "text ..." from its
input and ends with it. A plain window of Windows itself, not Tk: Tk hands the keyboard to a window
it shows (seen on a real Windows, 29 Dec 2026), and JARVIS would type into its own sign.
It lets clicks through, isn't in the task bar, and is left out of screen pictures.
"""
import ctypes
import sys
import threading
import time

TEXT = "JARVIS is working.  Press Esc or say \u201cstop\u201d to stop it."
# topmost, click-through, layered, never active, not in the task bar
_EX_STYLE = 0x8 | 0x20 | 0x80000 | 0x08000000 | 0x80
_STYLE = 0x80000000 | 0x00800000 | 0x1 | 0x200  # popup with a thin line, text in the middle


def _window():
    from ctypes import wintypes as w
    user, gdi = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    try:
        ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
    except (OSError, AttributeError):
        pass
    user.CreateWindowExW.argtypes = [w.DWORD, w.LPCWSTR, w.LPCWSTR, w.DWORD] + [ctypes.c_int] * 4 + [w.HWND, w.HMENU, w.HINSTANCE, w.LPVOID]
    user.CreateWindowExW.restype = w.HWND
    user.GetDC.argtypes, user.GetDC.restype = [w.HWND], w.HDC
    user.SendMessageW.argtypes = [w.HWND, w.UINT, w.WPARAM, w.LPARAM]
    user.ShowWindow.argtypes = [w.HWND, ctypes.c_int]
    user.SetLayeredWindowAttributes.argtypes = [w.HWND, w.DWORD, ctypes.c_ubyte, w.DWORD]
    user.SetWindowDisplayAffinity.argtypes = [w.HWND, w.DWORD]
    gdi.CreateFontW.restype, gdi.SelectObject.restype = w.HFONT, w.HGDIOBJ
    gdi.SelectObject.argtypes = [w.HDC, w.HGDIOBJ]
    gdi.GetTextExtentPoint32W.argtypes = [w.HDC, w.LPCWSTR, ctypes.c_int, ctypes.POINTER(w.SIZE)]
    gdi.GetDeviceCaps.argtypes = [w.HDC, ctypes.c_int]
    dc, size = user.GetDC(None), w.SIZE()
    font = gdi.CreateFontW(-11 * gdi.GetDeviceCaps(dc, 90) // 72, 0, 0, 0, 600, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
    gdi.SelectObject(dc, font)
    gdi.GetTextExtentPoint32W(dc, TEXT, len(TEXT), ctypes.byref(size))
    wide, high = size.cx + 40, size.cy + 14
    window = user.CreateWindowExW(_EX_STYLE, "STATIC", TEXT, _STYLE, (user.GetSystemMetrics(0) - wide) // 2, 0, wide, high, None, None, None, None)
    if not window:
        raise OSError("no window")
    user.SendMessageW(window, 0x30, font, 1)
    user.SetLayeredWindowAttributes(window, 0, 235, 2)
    user.SetWindowDisplayAffinity(window, 0x11)  # not in pictures of the screen (Windows 10 2004 and later)
    return user, window


def main() -> None:
    from ctypes import wintypes
    user, window = _window()
    wanted = {"on": False, "end": False, "text": TEXT}

    def read() -> None:
        for line in sys.stdin:
            line = line.strip()
            if line.startswith("text"):
                wanted["text"] = line[5:] or TEXT
            else:
                wanted["on"] = line == "on"
        wanted["end"] = True
    threading.Thread(target=read, daemon=True).start()
    shown, message, text = False, wintypes.MSG(), TEXT
    while not wanted["end"]:
        while user.PeekMessageW(ctypes.byref(message), None, 0, 0, 1):
            user.TranslateMessage(ctypes.byref(message))
            user.DispatchMessageW(ctypes.byref(message))
        if wanted["text"] != text:
            text = wanted["text"]
            user.SetWindowTextW(wintypes.HWND(window), text)
        if wanted["on"] != shown:
            shown = wanted["on"]
            user.ShowWindow(window, 8 if shown else 0)  # shown, but never made active
        time.sleep(0.05)


if __name__ == "__main__" and sys.platform == "win32":
    main()
