"""One-by-one check on a real Windows PC (GitHub runner), printed as a table.

Part 1: the any-app connector on real Windows apps it was never written for.
Part 2: every built-in command, as text through the real router and engine.

VERIFIED is JARVIS's own on-screen check, except where noted. No speech is
involved: this checks the actions, not the microphone.
"""
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

# (window name, how to start it, buttons to try in order)
APPS = [
    ("Notepad", ["notepad.exe"], ["File", "Edit", "View"]),
    ("Calculator", ["calc.exe"], ["Seven", "7"]),
    ("Character Map", ["charmap.exe"], ["Advanced view", "Select"]),
    ("Task Manager", ["taskmgr.exe"], ["Performance", "More details", "View"]),
    ("File Explorer", ["explorer.exe", "C:\\Windows"], ["View", "Sort", "Up"]),
    ("Settings", ["cmd", "/c", "start", "ms-settings:about"], ["System", "Home", "Bluetooth & devices"]),
    ("Paint", ["mspaint.exe"], ["File", "View"]),
    ("Registry Editor", ["regedit.exe"], ["File", "View", "Help"]),
    ("Event Viewer", ["cmd", "/c", "start", "eventvwr.msc"], ["Action", "View", "Help"]),
    ("Services", ["cmd", "/c", "start", "services.msc"], ["Action", "View", "Help"]),
    ("System Information", ["msinfo32.exe"], ["File", "View", "Help"]),
    ("Resource Monitor", ["resmon.exe"], ["CPU", "Memory", "Help"]),
    ("Control Panel", ["control.exe"], ["Programs", "Hardware and Sound"]),
    ("Remote Desktop Connection", ["mstsc.exe"], ["Show Options", "Help"]),
    ("Google Chrome", ["cmd", "/c", "start", "chrome", "--no-first-run", "https://example.com"], ["New Tab", "Reload"]),
    ("Microsoft\u200b Edge", ["cmd", "/c", "start", "msedge", "--no-first-run", "https://example.com"], ["New Tab", "Refresh"]),
    ("7-Zip", ["C:\\Program Files\\7-Zip\\7zFM.exe"], ["View", "Tools", "Help"]),
]

COMMANDS = [
    "type first words in notepad", "type hello from jarvis in notepad", "save notepad to jarvislive.txt", "close notepad",
    "open calculator", "calculate twelve times eight", "close calculator",
    "open file explorer", "close file explorer", "close file explorer",
    "open chrome", "go to example.com", "open new tab", "close tab",
    "search google for jhargram", "open youtube", "play lofi music on youtube", "play what asha synthetic sent me",
    "open amazon", "search amazon for stethoscope", "open spotify", "play lofi on spotify", "close google", "close spotify",
    "open twitter", "post a tweet saying test from jarvis", "open gmail", "read my unread gmail",
    "send message to nobody@example.com on gmail saying test", "open whatsapp", "open telegram",
    "open whatsapp web", "open telegram web",
    "what's the weather in kolkata", "remind me to check the drip in 10 minutes", "what are my reminders",
    "cancel my reminders", "set volume to forty", "mute", "unmute", "set brightness to fifty",
    "check the microphone", "check the speaker", "describe what you see", "generate an image of a lamp",
    "open paint", "open task manager", "open powershell", "open settings", "open microsoft word",
    "open notepad", "type shopping list in notepad",
    "type রোগী ভালো আছে in notepad", "close all tabs in notepad",
    "search for hello mom in whatsapp and open it",  # used to type and press Enter in whatever was in front (H1)
    "SECOND NOTEPAD", "type third note in notepad", "close notepad",
    "check the discharge summary for asha synthetic", "what can i press in notepad",
]


def row(kind, name, status, detail=""):
    print(f"ROW|{kind}|{name}|{status}|{' '.join(str(detail).split())[:170]}", flush=True)


def any_app():
    """Each app in its own process: one slow app must not stop the rest."""
    for n, (name, _s, _b) in enumerate(APPS):
        try:
            p = subprocess.run([sys.executable, __file__, "app", str(n)], capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=100)
            print(p.stdout, end="", flush=True)
            if "ROW|" not in p.stdout:
                row("app", name, "CRASHED", (p.stderr or "").strip().splitlines()[-1:] or "")
        except subprocess.TimeoutExpired:
            row("app", name, "TOO SLOW", "no answer in 100 seconds")


def one_app(n):
    from platform_adapters import any_app as ui
    for name, start, buttons in [APPS[n]]:
        try:
            subprocess.Popen(start)
        except Exception as e:
            row("app", name, "NOT ON THIS PC", type(e).__name__)
            continue
        window, problem = None, ""
        for _ in range(20):
            time.sleep(1)
            window, problem = ui.find_window(name)
            if window is not None:
                break
        if window is None:
            row("app", name, "NO WINDOW", problem)
            continue
        time.sleep(3)
        # How this app's window is built: nothing is open yet, so a "True" here
        # means the dialog check would wrongly refuse to close or type.
        try:
            inner = sorted({ui._class(e) or "(no class)" for e in window.descendants() if ui._type(e) == "Window"})
        except Exception as e:
            inner = [type(e).__name__]
        dialog = ui.dialog_open(name)
        row("shape", name, "OK" if dialog is False else "LOOK", f"question open: {dialog}; inner windows: {inner}")
        names = ui.list_names(window, limit=200)
        # The real voice path: the sentence, JARVIS's question, then the yes.
        from AgentCore.skills import build_default_registry
        reg, asked, out = build_default_registry(), None, None
        for b in buttons:
            asked = reg.run(f"press {b} in {name}")
            if asked.confirm is not None and not asked.not_done:  # an offer to be shown the button isn't an answer
                out = asked.confirm()
                break
        if out is None:
            row("app", name, "FAILED", f"{len(names)} named controls; {asked.text}")
        else:
            status = "FAILED" if not out.ok else "VERIFIED" if out.verified else "UNVERIFIED"
            row("app", name, status, f"{len(names)} named controls; asked: {asked.text} | {out.text}")
        try:
            window.close()
        except Exception:
            pass
        time.sleep(1)


def _front():
    from platform_adapters import verify
    return verify.front_process()


def show_me():
    """Shown once, with a real mouse click, then found by name (platform_adapters/show_me.py)."""
    from platform_adapters.gui_backend import GUIBackend
    for _ in range(3):  # the Windows 11 machine starts with its Search window open
        if _front() == "searchhost":
            GUIBackend().press("escape")
        time.sleep(1)
    for app, start, buttons in (("Registry Editor", ["regedit.exe"], ["View"]), ("Calculator", ["calc.exe"], ["Seven", "7"])):
        try:
            _show_me(app, start, buttons)
        except Exception as e:
            row("show me", app, "CRASHED", f"{type(e).__name__}: {e}")


def _show_me(app, start, buttons):
    import threading
    from platform_adapters.gui_backend import GUIBackend
    from pywinauto import mouse
    from AgentCore import about_you
    from AgentCore.skills import build_default_registry
    from platform_adapters import any_app as ui
    say = lambda what, ok, detail: row("show me", f"{app}: {what}", "OK" if ok else "FAILED", detail)  # noqa: E731
    subprocess.Popen(start)
    window = None
    for _ in range(20):
        time.sleep(1)
        window, problem = ui.find_window(app)
        if window is not None:
            break
    if window is None:
        return row("show me", app, "NO WINDOW", problem)
    time.sleep(2)

    def click_soon(x, y, how=mouse.click):  # only coordinates: this thread can't use UI Automation
        threading.Thread(target=lambda: (time.sleep(2), how(coords=(x, y))), daemon=True).start()

    def shown(what, name, how=mouse.click):
        """Asks for a button that isn't there, shows `name` with the mouse. Nothing may be pressed."""
        t, why = ui.aim(app, name, ui.PRESSABLE)
        if t is None:
            return say(what, False, f"{why} {ui.list_names(window, limit=60)!r}")
        asked, before = reg.run(f"press the {what} thing in {app}"), ui.snapshot(window)
        if asked.confirm is None:
            return say(what, False, asked.text)
        at = t.control.rectangle().mid_point()
        click_soon(at.x, at.y, how)
        out = asked.confirm()
        time.sleep(1.5)
        same = ui.snapshot(window) == before
        say(what, out.confirm is not None and f"'{t.name}'".lower() in out.text.lower() and same,
            f"{out.text} [at {at.x},{at.y}; {'nothing was pressed' if same else 'THE WINDOW CHANGED'}]")
    try:
        window.set_focus()
        reg = build_default_registry()
        asked = reg.run(f"press the picture list in {app}")
        say("asks", "You can show me" in asked.text, asked.text)
        for button in buttons:
            target, problem = ui.aim(app, button, ui.PRESSABLE)
            if target is not None:
                break
        if asked.confirm is None or target is None:
            return say("button", False, problem)
        spot, before = target.control.rectangle().mid_point(), ui.snapshot(window)
        click_soon(spot.x, spot.y)
        seen = asked.confirm()
        say("click", seen.confirm is not None and f"'{button}'" in seen.text, f"{seen.text} [at {spot.x},{spot.y}; in front: {_front()}]")
        time.sleep(1)
        say("the click pressed nothing", ui.snapshot(window) == before, "the window shows the same as before")
        if seen.confirm is not None:
            kept = seen.confirm()
            say("keep", kept.ok, kept.text)
            again = reg.run(f"press the picture list in {app}")
            say("found by name", again.text.startswith(f"Press '{button}'"), again.text)
            if again.confirm is not None:
                pressed = again.confirm()
                say("pressed by name", pressed.ok and pressed.verified, pressed.text)
            window.type_keys("{ESC}{ESC}")
            time.sleep(1)
        shown("double click", button, mouse.double_click)
        if app == "Registry Editor":
            t, why = ui.aim(app, "View", ui.PRESSABLE)
            if t is not None:
                ui.press(t)
            time.sleep(1)
            shown("open menu", "Refresh")
            GUIBackend().press("escape")
            GUIBackend().press("escape")
            time.sleep(1)
            window.type_keys("^f")
            time.sleep(1.5)
            shown("dialog", "Cancel")
            GUIBackend().press("escape")  # the dialog has the keyboard; its window has not
            time.sleep(1)
        elsewhere = reg.run(f"press the other list in {app}")
        if elsewhere.confirm is None:
            return say("click elsewhere", False, elsewhere.text)
        click_soon(2, 2)
        out = elsewhere.confirm()
        say("click elsewhere", out.confirm is None and "wasn't in" in out.text, out.text)
    finally:
        about_you.AboutYou().forget_everything()
        try:
            window.close()
        except Exception:
            pass


def commands():
    from AgentCore.intent_router import IntentRouter
    from AgentCore.odav_loop import ODAVLoop
    from platform_adapters import any_app as ui
    from platform_adapters import verify
    from platform_adapters.gui_backend import GUIBackend
    router, odav = IntentRouter(), ODAVLoop()
    for _ in range(3):  # the Windows 11 machine starts with its Search window open
        if verify.front_process() == "searchhost":
            GUIBackend().press("escape")
        time.sleep(1)
    for text in COMMANDS:
        if text == "SECOND NOTEPAD":  # two windows, one of them unsaved
            subprocess.Popen(["notepad.exe"])
            time.sleep(3)
            continue
        try:
            intent = router.classify(text)
            if intent.handler == "skill":
                r = router.skills.run(text)
                status = "OK (own check)" if r.ok else "SAID NO"
                detail = r.spoken()
            elif intent.handler == "action":
                r = odav.execute(text)
                detail = r.message
                unsure = re.search(r"couldn't (check|confirm|see|read)|didn't see|not signed in|can't (hear|tell)|not in front", detail, re.I)
                drafted = re.search(r"\bnot (sent|published)\b", detail)
                status = "FAILED" if not r.success else "PREPARED, NOT SENT" if drafted else "UNVERIFIED" if unsure else "VERIFIED"
            elif intent.handler == "ask_to_play":
                query = intent.extracted_entities["play"].message
                status, detail = "ASKS FIRST", f"Search YouTube for '{query}'? (nobody said yes, so nothing was sent)"
            else:
                gate = intent.extracted_entities.get("gate_result")
                out = ui.open_from_words(text) if intent.handler in ("action_no_adapter", "action_platform_unknown") else None
                if out is not None and out.code != "no_app":
                    status = "VERIFIED" if out.verified else "UNVERIFIED" if out.ok else "FAILED"
                    row("cmd", text, status, out.text)
                    continue
                status, detail = "NOT DONE", f"{intent.handler}: {getattr(gate, 'message', '')}"
        except Exception as e:
            status, detail = "CRASHED", f"{type(e).__name__}: {e}"
        if "notepad" in text and status == "FAILED":  # what stopped it (review W5)
            detail += f" [in front: {verify.front_process()}; question: {ui.dialog_found('Notepad')}]"
        if status == "FAILED" and re.search(r"gmail|amazon|whatsapp", text):
            detail += f" [in front: {verify.front_process()} '{(verify.active_title() or '')[:60]}']"
        row("cmd", text, status, detail)
        time.sleep(1)


def conversations():
    """Part 3: whole conversations through JARVIS's real turn handler, with the
    replies as text. Rows quote JARVIS; the last row of each says what a second,
    separate look at the PC found."""
    import threading
    os.environ.setdefault("JARVIS_PRACTICE_OPD_DIR", str(Path(os.environ.get("RUNNER_TEMP", ".")) / "practice_opd"))
    os.environ.setdefault("JARVIS_DISCHARGE_DIR", str(Path(os.environ.get("RUNNER_TEMP", ".")) / "practice_discharge"))
    for run in ("first", "second"):  # D3: 16 s when last measured, on another PC; the aim is under 3 s
        t = time.time()
        subprocess.run([sys.executable, "-c", "import jarvis; from AgentCore.intent_router import IntentRouter; from AgentCore.odav_loop import ODAVLoop; "
                        "IntentRouter(); ODAVLoop()"], cwd=ROOT, capture_output=True)
        row("time", f"start without speech models, {run} time", f"{time.time() - t:.1f} s")
    import jarvis
    from AgentCore import agent_loop
    from AgentCore.intent_router import IntentRouter
    from AgentCore.odav_loop import ODAVLoop
    from platform_adapters import any_app as ui
    from platform_adapters.verify import window_text, window_titles

    from platform_adapters import verify
    from platform_adapters.gui_backend import GUIBackend
    for _ in range(3):  # the Windows 11 machine starts with its Search window open
        if verify.front_process() == "searchhost":
            GUIBackend().press("escape")
        time.sleep(1)

    here = Path(os.environ.get("RUNNER_TEMP", ".")) / "jarvis_choices"
    os.environ.setdefault("JARVIS_PERMISSIONS_FILE", str(here / "permissions.json"))
    os.environ.setdefault("JARVIS_WORDS_DIR", str(here / "words"))
    os.environ["JARVIS_WORDS_UPDATE"] = "0"  # until its own part below

    def talk(title, *said):
        s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
        s.state, s._state_lock, s._running, s._last_activity = jarvis.JarvisState.LISTEN, threading.Lock(), True, time.time()
        replies = list(said)

        class Ear:
            def listen_once(self, *a, **k):
                if not replies:
                    s._running = False
                    return ""
                row("said", title, "PERSON", replies[0])
                return replies.pop(0)
        s._stt, s._router, s._odav = Ear(), IntentRouter(), ODAVLoop()
        s._speak = lambda text, *a, **k: row("said", title, "JARVIS", text)
        s._return_to_sleep = s._set_state = lambda *a, **k: None
        s._pending_install = s._pending_resume = s._pending_level6_apply = s._pending_skill = None
        s._availability_rescanner = s._session_memory = s._learning = None
        try:
            s._conversation_loop(single_command=False)
        except Exception as e:
            row("said", title, "CRASHED", f"{type(e).__name__}: {e}")

    def opd_window():
        return [t for t in window_titles() or [] if "Practice OPD" in t]

    talk("practice OPD", "start the practice queue", "show the patient list", "next patient", "note for this patient fever for seven days",
         "next patient", "this patient is not here", "undo the last patient change", "push token 5 in ten minutes", "what's my next appointment", "who is next")
    time.sleep(2)
    row("check", "practice OPD window", "SEEN" if opd_window() else "NOT SEEN", opd_window())
    # Edge doesn't tell Windows what is on the page, so read a picture of it.
    try:
        from platform_adapters import by_picture
        from platform_adapters.verify import _uia_desktop
        w = next(w for w in _uia_desktop().windows() if "Practice OPD" in (w.window_text() or ""))
        by_picture._in_front(w)
        time.sleep(1)
        text = " ".join(p[0] for p in (by_picture.read_all(by_picture._grab(w)[1]) or [[]])[0])
    except Exception as e:
        text = f"{type(e).__name__}: {e}"
    want = ("invented", "Waiting", "Bimal", "Done", "Asha", "fever for seven days", "Booked for later")
    row("check", "practice OPD page, read from a picture", "RIGHT" if all(x.lower() in text.lower() for x in want) else "LOOK",
        "missing: " + ", ".join(x for x in want if x.lower() not in text.lower()) + " | " + text[:120])

    talk("practice discharge board", "start the practice discharge board", "show the discharge board", "bed 4 can go home", "the summary for bed 4 is ready", "the family says the medicines for bed 4 are given",
         "the medicines for bed 4 are given", "the family confirms the medicines for bed 4", "asked the insurer for bed 4", "what is holding bed 4", "bed 4 has left", "no", "who can leave now")
    row("check", "discharge board window", "SEEN" if any("Practice discharge board, step 6" in t for t in window_titles() or []) else "NOT SEEN", [t for t in window_titles() or [] if "discharge" in t])

    subprocess.run(["taskkill", "/im", "notepad.exe", "/f"], capture_output=True)
    note = "patient will open the file tomorrow"
    talk("agent, all yes", f"open notepad and type {note} in notepad", "yes", "yes")
    time.sleep(1)
    text = window_text("Notepad") or ""
    row("check", "agent: the note in Notepad", "RIGHT" if note in text else "WRONG", text[:160])
    talk("agent, no at the writing step", "open notepad and type this must not appear in notepad", "yes", "no")
    time.sleep(1)
    row("check", "agent: a refused step", "RIGHT" if "must not appear" not in (window_text("Notepad") or "") else "WRONG")
    talk("agent, no at the start", "open calculator and type hello in notepad", "no")
    time.sleep(1)
    row("check", "agent: a refused plan", "RIGHT" if ui.find_window("Calculator")[0] is None else "WRONG")

    # The permission choices, by voice: auto needs a yes, then works without questions.
    from AgentCore import permissions, vocabulary
    talk("permission", "what are your permissions", "switch to auto mode", "no", "switch to auto mode", "yes", "which mode are you in")
    row("check", "auto is on after a yes", "RIGHT" if agent_loop.mode() == "auto" else "WRONG", agent_loop.mode())
    subprocess.run(["taskkill", "/im", "notepad.exe", "/f"], capture_output=True)
    time.sleep(1)
    # Windows 11's Notepad brings its old notes back; this part needs an empty one.
    for old in Path(os.environ.get("LOCALAPPDATA", ".")).glob("Packages/Microsoft.WindowsNotepad_*/LocalState/TabState/*"):
        for _ in range(10):  # the closed Notepad may hold its file for some seconds more
            try:
                old.unlink(missing_ok=True)
                break
            except PermissionError:
                time.sleep(1)
    note = "the ward round starts at nine"
    talk("agent, auto", f"open paint and then open calculator and then open notepad and type {note} in notepad")
    time.sleep(1)
    text = window_text("Notepad") or ""
    row("check", "auto: the note in Notepad", "RIGHT" if note in text else "WRONG", text[:160])
    for name in ("Paint", "Calculator"):
        row("check", f"auto: {name} is open", "RIGHT" if ui.find_window(name)[0] is not None else "WRONG")
    talk("agent, auto, a note that has text", "open notepad and type this is another patient in notepad", "no")
    time.sleep(1)
    row("check", "auto: nothing added to an old note", "RIGHT" if "another patient" not in (window_text("Notepad") or "") else "WRONG")
    talk("agent, auto, a step that always asks", "open notepad and then close notepad", "no")
    row("check", "auto: closing was refused", "RIGHT" if ui.find_window("Notepad")[0] is not None else "WRONG")
    subprocess.run(["taskkill", "/im", "mspaint.exe", "/f"], capture_output=True)
    time.sleep(1)
    import ctypes
    ctypes.windll.user32.keybd_event(0x1B, 0, 0, 0)  # Escape goes down
    talk("agent, auto, Escape held", "open paint and then open calculator")
    ctypes.windll.user32.keybd_event(0x1B, 0, 2, 0)
    row("check", "auto: Escape stopped it", "RIGHT" if ui.find_window("Paint")[0] is None else "WRONG")
    talk("permission", "ask me every time")
    row("check", "asking again", "RIGHT" if agent_loop.mode() == "supervised" else "WRONG", agent_loop.mode())

    # The list of medicines: only after a yes, really from GitHub.
    os.environ["JARVIS_WORDS_UPDATE"] = "1"
    looked = here / "words" / "last_look.txt"
    vocabulary._made_at = lambda: 0.0  # as if the list on this PC were old
    talk("words, no", "open notepad", "goodbye", "no")
    row("check", "words: a no doesn't connect", "RIGHT" if not looked.exists() else "WRONG")
    talk("words, an order", "how old is your word list", "update your word list")
    row("check", "words: an order connects once", "RIGHT" if looked.exists() and permissions.get("words") == "ask" else "WRONG", vocabulary.age())


if __name__ == "__main__":
    if sys.argv[1] == "app":
        one_app(int(sys.argv[2]))
    else:
        {"apps": any_app, "commands": commands, "conversations": conversations, "show_me": show_me}[sys.argv[1]]()
