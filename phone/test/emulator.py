"""Tries the built app on an emulated phone: python phone/test/emulator.py app.apk

Reads the screen as a screen reader does (uiautomator), types and taps like a person, and
waits for a reminder to ring. No microphone, no contacts and no PC there.
"""
import re, subprocess, sys, time

APP = "io.github.sonic445byte.jarvis"
right = []


def adb(*a, wait=40):
    try:
        return subprocess.run(["adb", *a], capture_output=True, text=True, timeout=wait, errors="replace").stdout
    except subprocess.TimeoutExpired:
        print("ROW|slow|" + " ".join(a)[:60], flush=True)
        return ""


def screen():
    for _ in range(4):
        adb("shell", "rm", "-f", "/sdcard/s.xml")
        said = adb("shell", "uiautomator", "dump", "/sdcard/s.xml")
        if "dumped" not in said:
            print("ROW|no picture of the screen|" + said.strip()[:100], flush=True)
            continue
        x = adb("exec-out", "cat", "/sdcard/s.xml")
        if "<node" in x:
            return x.replace("&#10;", " ").replace("&apos;", "'").replace("&quot;", '"').replace("&amp;", "&")
        time.sleep(1)
    return ""


def at(words, x=None):
    """The middle of the thing with these words, or None."""
    m = re.search(r'<node[^>]*(?:text|content-desc)="[^"]*' + re.escape(words) + r'[^"]*"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', x or screen())
    return m and ((int(m[1]) + int(m[3])) // 2, (int(m[2]) + int(m[4])) // 2)


def until(words, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        x = screen()
        if words in x:
            return x
        time.sleep(1)
    return ""


def tap(words):
    p = at(words)
    if p:
        adb("shell", "input", "tap", *map(str, p))
        time.sleep(1.2)
    return bool(p)


def field():
    m = re.findall(r'<node[^>]*class="android.widget.EditText"[^>]*bounds="\[(\d+),(\d+)\]\[(\d+),(\d+)\]"', screen())
    return m and ((int(m[-1][0]) + int(m[-1][2])) // 2, (int(m[-1][1]) + int(m[-1][3])) // 2)


def say(text):
    p = field()
    if not p:
        return
    adb("shell", "input", "tap", *map(str, p))
    time.sleep(1)
    adb("shell", "input", "text", text.replace(" ", "%s"))
    adb("shell", "input", "keyevent", "66")
    time.sleep(1.5)


def check(what, good, more=""):
    right.append(bool(good))
    print(f"ROW|{what}|{'RIGHT' if good else 'WRONG'}|{more}", flush=True)


def texts():
    return " / ".join(t for t in re.findall(r'(?:text|content-desc)="([^"]+)"', screen()))[:600]


adb("install", "-r", sys.argv[1], wait=300)
adb("logcat", "-c")
adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
check("the app opens and greets", until("JARVIS.", 90), texts())
tap("Start")
check("it starts", until("What can I do for you", 30), texts())
say("what is 12 times 8")
check("a sum", until("That makes 96", 15), texts())
say("remind me in 1 minutes to drink water")
check("a reminder is set", until("drink water", 15), texts())
if at("Allow"):
    tap("Allow")
adb("shell", "pm", "grant", APP, "android.permission.POST_NOTIFICATIONS")
adb("shell", "input", "keyevent", "3")  # home: it must ring with the app in the background
rang = False
for _ in range(200):
    rang = "drink water" in adb("shell", "dumpsys", "notification", "--noredact")
    if rang:
        break
    time.sleep(1)
check("it rings while the app is closed", rang)
adb("shell", "am", "force-stop", APP)
adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
check("it remembers the person", until("What can I do for you", 60), texts())
say("open settings")
time.sleep(4)
front = adb("shell", "dumpsys", "activity", "activities")
check("it opens another app", re.search(r"(?:topResumedActivity|mResumedActivity|ResumedActivity).*settings", front, re.I), (re.findall(r"ResumedActivity[^\n]*", front) or [""])[0][:160])
adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
time.sleep(2)
say("torch on")
check("no torch here, and it says so or lights it", until("torch", 10), texts())
tap("My PC")
check("the PC page", until("pair my phone", 15), texts())
tap("More")
check("what is planned", until("Coming soon", 15), "")
adb("shell", "input", "keyevent", "4")
check("back goes to Talk", until("Or type here", 15), "")
adb("shell", "am", "start", "-W", "-a", "android.intent.action.ASSIST", "-n", f"{APP}/.MainActivity")
x = until("RECORD_AUDIO", 4) or screen()
check("as the assistant it wants to listen", "record audio" in x.lower() or "listening" in x.lower() or "microphone" in x.lower() or "speech into text" in x.lower(), texts())
crash = [l for l in adb("logcat", "-d").splitlines() if "FATAL EXCEPTION" in l or ("chromium" in l and "Error" in l)]
check("no crash", not crash, " ".join(crash)[:400])
print(f"ROW|ALL|{sum(right)} of {len(right)} right|")
sys.exit(0 if all(right) else 1)
