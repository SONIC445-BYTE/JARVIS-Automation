"""The line at the top of the screen while JARVIS works: "JARVIS is working. Escape stops it."

Started by AgentCore/halt.py as its own program; reads "on" and "off" from its input and
ends with it. The window never takes the keyboard, lets clicks through, isn't in the task
bar, and is left out of screen pictures, so JARVIS doesn't look at its own sign.
"""
import ctypes
import sys
import threading
import tkinter

TEXT = "JARVIS is working.  Press Esc or say \u201cstop\u201d to stop it."


def _no_focus(root) -> None:
    user = ctypes.WinDLL("user32")
    user.GetParent.argtypes, user.GetParent.restype = [ctypes.c_void_p], ctypes.c_void_p
    user.GetWindowLongPtrW.argtypes, user.GetWindowLongPtrW.restype = [ctypes.c_void_p, ctypes.c_int], ctypes.c_ssize_t
    user.SetWindowLongPtrW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t]
    user.SetWindowDisplayAffinity.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    window = user.GetParent(root.winfo_id()) or root.winfo_id()
    # layered, click-through, no focus, not in the task bar
    user.SetWindowLongPtrW(window, -20, user.GetWindowLongPtrW(window, -20) | 0x80000 | 0x20 | 0x08000000 | 0x80)
    user.SetWindowDisplayAffinity(window, 0x11)  # not in pictures of the screen (Windows 10 2004 and later)


def main() -> None:
    root = tkinter.Tk()
    root.withdraw()
    root.overrideredirect(True)
    root.attributes("-topmost", True)
    root.attributes("-alpha", 0.92)
    tkinter.Label(root, text=TEXT, bg="#17131f", fg="#d9ccff", font=("Segoe UI", 11), padx=16, pady=6).pack()
    root.update_idletasks()
    root.geometry(f"+{(root.winfo_screenwidth() - root.winfo_reqwidth()) // 2}+0")
    if sys.platform == "win32":
        _no_focus(root)

    wanted = {"on": False, "end": False}

    def read() -> None:
        for line in sys.stdin:
            wanted["on"] = line.strip() == "on"
        wanted["end"] = True
    threading.Thread(target=read, daemon=True).start()

    def follow(shown: bool = False) -> None:
        if wanted["end"]:
            root.destroy()
            return
        if wanted["on"] != shown:
            shown = wanted["on"]
            (root.deiconify if shown else root.withdraw)()
        root.after(60, follow, shown)
    follow()
    root.mainloop()


if __name__ == "__main__":
    main()
