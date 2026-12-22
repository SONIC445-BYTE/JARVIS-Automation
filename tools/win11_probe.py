"""Temporary probe (branch probe/win11, never merged): Notepad on Windows 11."""
import subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platform_adapters import any_app as ui, verify
from platform_adapters.gui_backend import GUIBackend
b = GUIBackend()


def say(*a): print("PROBE|", *a, flush=True)
def front(): return f"{verify.front_process()!r} {verify.active_title()!r}"


def dump(tag):
    say(tag, "| front", front(), "| dialog", ui.dialog_open("Notepad"), "| in text", ui.typing_in_text("notepad"),
        "| doc", repr(verify.document_text(r"Notepad$"))[:60])
    for w in ui._desktop().windows():
        if "otepad" in ui._name(w):
            say("  WIN", repr(ui._name(w)), ui._class(w), "enabled", w.is_enabled())
            for e in w.descendants():
                if ui._type(e) in ("Window", "Pane", "Button", "Group", "Document", "Edit", "TabItem", "MenuItem"):
                    say("    ", ui._type(e), repr(ui._class(e)), repr(ui._name(e))[:50])


def run():
    subprocess.Popen("start notepad", shell=True)
    time.sleep(8); dump("opened")
    say("activate", b.activate_window("Notepad"), front())
    if ui.typing_in_text("notepad"):
        b.type_text("probe text"); time.sleep(1)
    dump("typed")
    say("close key", b.close_window("Notepad")); time.sleep(3); dump("after close key")
    b.press("escape"); time.sleep(1); dump("after escape")
    w, p = ui.find_window("Notepad")
    if w is not None:
        el, p = ui.find_control(w, "File", ui.PRESSABLE)
        if el is None: say("File:", p)
        else:
            try: ui._activate(el); say("File pressed", front())
            except Exception as e: say("File press error", repr(e)[:300], "enabled", el.is_enabled())


try: run()
except Exception as e: say("CRASH", repr(e)[:300])
