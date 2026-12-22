"""Temporary probe (branch probe/win11, never merged): how Windows 11 behaves."""
import subprocess, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
from platform_adapters import any_app as ui, verify
from platform_adapters.gui_backend import GUIBackend


def say(*a): print("PROBE|", *a, flush=True)


def front(): return f"{verify.front_process()!r} {verify.active_title()!r}"


def patterns(el):
    out = []
    for p in ("iface_invoke", "iface_toggle", "iface_selection_item", "iface_expand_collapse", "iface_value"):
        try:
            getattr(el, p); out.append(p[6:])
        except Exception as e:
            out.append(f"no {p[6:]}({type(e).__name__})")
    return out


def menu(app, start, name):
    subprocess.Popen(start); time.sleep(6)
    for how, call in (("iface_expand_collapse", "Expand"), ("iface_invoke", "Invoke")):
        w, p = ui.find_window(app)
        if w is None: say(app, "no window", p); return
        el, p = ui.find_control(w, name, ui.PRESSABLE)
        if el is None: say(app, name, p); return
        say(app, name, ui._type(el), ui._class(el), patterns(el), "front:", front())
        a = ui.snapshot(w); h = ui._handles(ui._desktop())
        try:
            getattr(getattr(el, how), call)(); r = "ok"
        except Exception as e:
            r = repr(e)[:300]
        time.sleep(1)
        b = ui.snapshot(w); say(app, call, "->", r, "| content changed:", a != b, "| windows changed:", h != ui._handles(ui._desktop()), len(a), len(b))
        GUIBackend().press("escape"); time.sleep(1)
    try: w.close()
    except Exception as e: say("close", repr(e)[:100])
    time.sleep(1)


def focus():
    say("front at start", front())
    t = time.time(); subprocess.Popen("start notepad", shell=True)
    last = None
    while time.time() - t < 25:
        f = front()
        if f != last: say(f"{time.time()-t:5.1f}s", f); last = f
        time.sleep(0.2)
    b = GUIBackend()
    say("activate", b.activate_window("Notepad"), front())
    say("typing_in_text", ui.typing_in_text("notepad"))


def prompt():
    b = GUIBackend()
    if ui.typing_in_text("notepad"): b.type_text("probe text")
    time.sleep(1); say("doc", repr(verify.document_text(r"Notepad$"))[:80], "dialog", ui.dialog_open("Notepad"))
    b.close_window("Notepad"); time.sleep(3)
    say("after alt+f4: dialog", ui.dialog_open("Notepad"), "front", front(), "titles", [x for x in verify.window_titles() or [] if "otepad" in x])
    for w in ui._desktop().windows():
        if "otepad" in ui._name(w):
            for e in w.descendants():
                if ui._type(e) in ("Window", "Pane", "Button", "Group") : say("  el", ui._type(e), repr(ui._class(e)), repr(ui._name(e))[:40])
    b.press("escape"); time.sleep(1)
    say("after escape: dialog", ui.dialog_open("Notepad"), front())


def calc():
    t = time.time(); subprocess.Popen("start calc", shell=True)
    last = None
    while time.time() - t < 12:
        s = (verify.calculator_display(), front())
        if s != last: say(f"calc {time.time()-t:5.1f}s", s); last = s
        time.sleep(0.2)
    b = GUIBackend(); say("activate", b.activate_window("Calculator"), front())
    b.press("escape"); b.type_text("12*8"); b.press("enter")
    for i in range(8):
        time.sleep(0.4); say("display", verify.calculator_display())


for f in (focus, prompt, calc, lambda: menu("Notepad", ["notepad.exe"], "File"),
          lambda: menu("7-Zip", ["C:\\Program Files\\7-Zip\\7zFM.exe"], "View")):
    try: f()
    except Exception as e: say("CRASH", repr(e)[:300])
