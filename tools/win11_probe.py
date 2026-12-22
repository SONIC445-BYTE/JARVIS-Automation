"""Temporary probe (branch probe/win11, never merged): the new Notepad on Windows 11."""
import subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platform_adapters import any_app as ui, verify
from platform_adapters.gui_backend import GUIBackend
b = GUIBackend()


def say(*a): print("PROBE|", *a, flush=True)
def front(): return f"{verify.front_process()!r} {verify.active_title()!r}"


def focus():
    try:
        from pywinauto.uia_defines import IUIA
        e = IUIA().iuia.GetFocusedElement()
        return f"type {e.CurrentControlType} class {e.CurrentClassName!r} name {e.CurrentName!r}"
    except Exception as x:
        return repr(x)[:80]


def dump(tag, full=False):
    say(tag, "| front", front(), "| focus", focus(), "| dialog", repr(ui.dialog_found("Notepad")), "| in text",
        ui.typing_in_text("notepad"), "| doc", repr(verify.document_text(r"Notepad$"))[:80])
    for w in ui._desktop().windows():
        if "otepad" in ui._name(w) or ui.process_name(w) == "notepad":
            say("  WIN", repr(ui._name(w)), ui._class(w))
            seen = {}
            for e in w.descendants():
                k = (ui._type(e), ui._class(e), ui._name(e)[:40])
                if full or ui._type(e) in ("Window", "Button", "TabItem", "Document", "Edit"):
                    seen[k] = seen.get(k, 0) + 1
            for k, n in seen.items(): say("    ", *map(repr, k), n if n > 1 else "")


def settle():
    for _ in range(5):
        if verify.front_process() == "searchhost": b.press("escape")
        time.sleep(1)


def run():
    settle(); say("start", front())
    t = time.time(); subprocess.Popen("start notepad", shell=True)
    while time.time() - t < 40 and not any("otepad" in x for x in verify.window_titles() or []): time.sleep(0.3)
    say(f"window after {time.time()-t:.1f}s"); time.sleep(3); dump("opened", True)
    say("activate", b.activate_window("Notepad"), front(), focus())
    b.type_text("probe text one"); t = time.time()
    for _ in range(12): say(f"  +{time.time()-t:.1f}s doc", repr(verify.document_text(r"Notepad$"))[:80]); time.sleep(0.25)
    b.press("enter"); time.sleep(1); dump("typed")
    say("close key", b.close_window("Notepad"))
    for _ in range(4): time.sleep(1); dump("after close key")
    b.press("escape"); time.sleep(1); dump("after escape")
    subprocess.Popen("start notepad", shell=True); time.sleep(8); dump("opened again")


try: run()
except Exception as e: say("CRASH", repr(e)[:300])
