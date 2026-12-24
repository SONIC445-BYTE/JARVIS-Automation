"""Pressing by picture on a real Windows desktop, in a program that hides its
buttons. The sentence, JARVIS's question and the yes are real; the program itself
writes down what was pressed, so JARVIS isn't marking its own work."""
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
os.environ.setdefault("JARVIS_CLINICAL_AUDIT_LOG_DIR", tempfile.mkdtemp())
log = Path(tempfile.mkdtemp()) / "pressed.txt"
log.write_text("", encoding="utf-8")
program = subprocess.Popen([sys.executable, str(Path(__file__).with_name("old_program.py")), str(log)], stdin=subprocess.PIPE, text=True)
time.sleep(4)

from AgentCore.skills import any_app  # noqa: E402
from AgentCore.skills.base import SkillRegistry  # noqa: E402
from platform_adapters import any_app as ui  # noqa: E402

skills = SkillRegistry(any_app.make_skills())
print("loaded")
window, _ = ui.find_window("Old Ward Program")
from platform_adapters import verify  # noqa: E402
for _ in range(5):  # the Windows 11 test machine starts with its Search panel open
    if verify.front_process() == "searchhost":
        import pyautogui
        pyautogui.press("escape")
    time.sleep(1)
print("In front:", verify.front_process(), "|", verify.active_title())
print("Buttons Windows knows about:", ui.list_names(window) if window is not None else "no window")
good = bad = 0


def tell(line):
    program.stdin.write(line + "\n")
    program.stdin.flush()
    time.sleep(1.2)


def check(title, name, want_pressed, want, between=()):
    """`want`: True seen, None unsure, "refused" after the yes, "no question"."""
    global good, bad
    before = log.read_text(encoding="utf-8").split("\n")[:-1]
    t = time.time()
    asked = skills.run(f"press {name} in Old Ward Program")
    asked_in = time.time() - t
    for line in between:
        tell(line)
    t = time.time()
    out = asked.confirm() if asked.confirm and not asked.not_done else None
    took = time.time() - t
    time.sleep(.5)
    pressed = log.read_text(encoding="utf-8").split("\n")[:-1][len(before):]
    got = "no question" if out is None else "refused" if not out.ok else out.verified
    ok = pressed == want_pressed and got == want
    good, bad = good + ok, bad + (not ok)
    print(f"{'RIGHT' if ok else 'WRONG'} | {title} | pressed {pressed} | {got} | question {asked_in:.1f} s, press {took:.1f} s | {asked.text if out is None else out.text}"
          + (f" [in front: {verify.front_process()}]" if not ok else ""))


check("a button with two words", "Next patient", ["Next patient"], True)
check("Save, with Save as beside it", "Save", ["Save"], True)
check("a button that changes nothing", "Remarks", ["Remarks"], None)
check("the same name twice", "Print", [], "no question")
check("a name that isn't there", "Discharge", [], "no question")
check("another patient came up before the yes", "Save", [], "refused", ["other patient"])
check("something lies on top", "Save", [], "refused", ["cover"])
tell("uncover")
check("the window was moved before the yes", "Save", ["Save"], True, ["move"])
tell("clock")
check("a running clock on the screen", "Next patient", ["Next patient"], True)
tell("clock")
tell("say Enter your password")
check("a password is asked for", "Save", [], "no question")
tell("say Enter PIN")
check("a PIN is asked for", "Save", [], "no question")
tell("say Bed 4   MRN 100234")
check("one digit of a record number changed before the yes", "Save", [], "refused", ["say Bed 4   MRN 100284"])
check("the bed number changed before the yes", "Save", [], "refused", ["say Bed 5   MRN 100284"])
check("nothing changed", "Save", ["Save"], True)
tell("say ")
check("paying", "Pay now", [], "no question")
print(f"TOTAL {good} right, {bad} wrong")
tell("quit")
