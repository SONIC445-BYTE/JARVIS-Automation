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
            if asked.confirm is not None:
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


if __name__ == "__main__":
    if sys.argv[1] == "app":
        one_app(int(sys.argv[2]))
    else:
        {"apps": any_app, "commands": commands}[sys.argv[1]]()
