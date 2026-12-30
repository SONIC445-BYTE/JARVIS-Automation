"""Tries the built app on an emulated phone: python phone/test/emulator.py app.apk

Reads pictures of the screen, types and taps like a person, and waits for a reminder to ring. No microphone, no contacts and no PC there.
"""
import os, re, subprocess, sys, time

APP = "io.github.sonic445byte.jarvis"
right = []
DIED = r"(?:jarvis|sandboxed_process|webview).*(?:died|[Kk]ill|crash|ANR)|(?:died|[Kk]ill|ANR in|FATAL|Fatal signal|crash).*(?:jarvis|sandboxed_process|webview)|lowmemorykiller: Kill|INFO:CONSOLE.*Error"


def adb(*a, wait=40):
    try:
        r = subprocess.run(["adb", *a], capture_output=True, text=True, timeout=wait, errors="replace")
        if r.returncode:
            print(f"ROW|adb {' '.join(a)[:60]}|{r.returncode}|{r.stderr.strip()[:200]}", flush=True)
            if "offline" in r.stderr or "not found" in r.stderr or "no devices" in r.stderr:
                print("ROW|the emulator itself has ended|", flush=True)
                os._exit(3)
        return r.stdout
    except subprocess.TimeoutExpired:
        print("ROW|slow|" + " ".join(a)[:60], flush=True)
        return ""


def lines(png):
    """The rows of words of a picture, with their places: dark words, then the white ones on coloured buttons."""
    from PIL import Image
    Image.open(png).convert("L").point(lambda v: 0 if v > 215 else 255).save("white.png")
    out = []
    for picture in (png, "white.png"):
        said = subprocess.run(["tesseract", picture, "-", "--psm", "11", "tsv"], capture_output=True, text=True).stdout
        rows = {}
        for r in said.splitlines()[1:]:
            c = r.split("\t")
            if len(c) == 12 and c[11].strip():
                rows.setdefault(tuple(c[1:5]), []).append((c[11].strip(), *map(int, c[6:10])))
        out += rows.values()
    return out


def screen():
    """What stands on the screen. By picture: Android's own reader waits for a moment without any movement."""
    for _ in range(4):
        adb("shell", "rm", "-f", "/data/local/tmp/s.png")
        said = adb("shell", "screencap", "-p", "/data/local/tmp/s.png", "2>&1")
        adb("pull", "/data/local/tmp/s.png", "screen.png")
        try:
            return lines("screen.png")
        except OSError as e:  # PIL's "cannot identify" is one as well
            size = os.path.getsize("screen.png") if os.path.exists("screen.png") else None
            print("ROW|no picture|", said.strip()[:200], type(e).__name__, size, flush=True)
            time.sleep(2)
    return []


def flat(x):
    return re.sub(r"[^a-z0-9]|[il1]", "", x.lower())  # I, l and | look the same in a picture


def at(words, x=None):
    """The middle of these words, or None."""
    want = [flat(w) for w in words.split() if flat(w)]
    rows = x if x is not None else screen()
    for row in sorted(rows, key=lambda r: [flat(w[0]) for w in r] != want):  # a button "Allow" before a sentence with it
        have = [flat(w[0]) for w in row]
        for i in range(len(have)):
            for j in range(i + 1, len(have) + 1):  # the reader sometimes glues two words: "Ortype here"
                if "".join(have[i:j]) == "".join(want):
                    a, b = row[i], row[j - 1]
                    return (a[1] + b[1] + b[3]) // 2, a[2] + a[4] // 2


def has(words, x):
    return flat(words) in flat("".join(w[0] for row in x for w in row))


def until(words, seconds=40):
    end = time.time() + seconds
    while time.time() < end:
        x = screen()
        if has(words, x):
            return x
        time.sleep(1)
    return []


def tap(words):
    p = at(words)
    if p:
        adb("shell", "input", "tap", *map(str, p))
        time.sleep(1.2)
    return bool(p)


def field():
    return at("Or type here")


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
    if not good:  # what Android itself says about this app
        for x in [x for x in adb("logcat", "-d").splitlines() if re.search(DIED, x)][-12:]:
            print("ROW|    " + x[:260], flush=True)


def texts():
    return " / ".join(" ".join(w[0] for w in row) for row in screen())[:600]


print("ROW|phone|", adb("devices").split("\n")[1:3], adb("shell", "getprop", "ro.build.version.sdk").strip(), "| install:", adb("install", "-r", sys.argv[1], wait=300).strip()[-80:], flush=True)
print("ROW|before the app|", len(screen()), "rows of words", flush=True)
adb("logcat", "-c")
adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
check("the app opens and greets", until("JARVIS.", 90), texts())
tap("Start")
check("it starts", until("What can I do for you", 30), texts())
say("what is 12 times 8")
check("a sum", until("That makes 96", 15), texts())
say("remind me in 1 minutes to drink water")
if until("send you notifications", 8):
    tap("Allow")
check("a reminder is set", until("drink water", 15), texts())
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
say("why is the sky blue")
check("an open question asks for the online AI", until("need an online AI", 15), texts())
tap("Set it up")
check("it says who gets the questions", until("Never write about a patient", 15), texts())
tap("Your key")
adb("shell", "input", "text", "AIzaNotARealKey-1234567890")
adb("shell", "input", "keyevent", "66")
check("the key is kept, and the real service says that it is no real one", until("accepted", 40), texts())
tap("Close")
check("it is in the phone's safe", until("The key is saved", 15), texts())
tap("Talk")
say("rahul das has dengue what should i do")
check("nothing about a patient goes out", until("real patient", 15), texts())
say("why is the sky blue")
check("the answer of the real service reaches the chat", until("accepted", 40), texts())
say("what is 5 times 6")
check("JARVIS's own answers stay in the open chat", until("That makes 30", 15) and has("sky blue", screen()), texts())
p = at("makes")
if p:  # hold a word, "Select all", "Copy", and put it into the line below: only this one answer may be in it
    adb("shell", "input", "swipe", *map(str, p), *map(str, p), "900")
    time.sleep(1.5)
    tap("Select all") or (tap("More options"), tap("Select all"))
    time.sleep(1)
    tap("Copy")
    p = field()
    adb("shell", "input", "tap", *map(str, p or (300, 1500)))
    time.sleep(1.5)
    adb("shell", "input", "keyevent", "279")
    time.sleep(1.5)
x = [" ".join(w[0] for w in row) for row in screen()]
# the line to write in stands beside the "+" and grows upwards: with more in it, its last words would stand there
check("select all takes one answer and nothing else", any(re.match(r"\+ ?That makes 30\W*$", r) for r in x), " / ".join(x)[:600])
adb("shell", "input", "keyevent", *["67"] * 24)  # away with it
adb("shell", "input", "keyevent", "4")  # and with the keyboard
adb("root")
time.sleep(4)
adb("logcat", "-c")
print("ROW|the part that holds an answer in the background|" + adb("shell", "am", "start-foreground-service", "-n", f"{APP}/.Writing").strip()[:200], flush=True)
time.sleep(1)
adb("shell", "input", "keyevent", "3")
time.sleep(6)
said = adb("shell", "dumpsys", "activity", "services", APP)
check("it starts, and ends by itself when nothing is written", ".Writing" not in said and not re.search(r"FATAL|ForegroundService.*Exception", adb("logcat", "-d", "-s", "AndroidRuntime", "ActivityManager")), said[:200])
adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
until("Or type here", 20)
tap("My PC")
check("the PC page", until("pair my phone", 15), texts())
tap("More")
check("what it can do", until("What I can do", 15), texts())
for _ in range(8):
    if has("Coming soon", screen()):
        break
    adb("shell", "input", "swipe", "540", "1500", "540", "900", "400")
    time.sleep(1)
check("what is planned", until("Coming soon", 6), texts())
adb("shell", "input", "keyevent", "4")
check("back goes to Talk", until("Or type here", 15), "")
adb("shell", "am", "start", "-W", "-a", "android.intent.action.ASSIST", "-n", f"{APP}/.MainActivity")
x = until("record audio", 6) or screen()
check("as the assistant it wants to listen", any(has(w, x) for w in ("record audio", "listening", "microphone", "speech into text")), texts())


def updates(folder):
    """JARVIS brings itself up to date, from a page on this PC: first with a tap, then by itself, and not with a strange file or key."""
    import hashlib, json, threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    offer = {}

    class Page(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/releases":
                body = json.dumps([{"tag_name": f"phone-0.5-{offer['n']}", "draft": False, "assets": [{"name": "JARVIS-phone.apk", "size": len(offer["file"]), "digest": "sha256:" + offer["sha"],
                                                                                                         "browser_download_url": "http://10.0.2.2:8123/moved"}]}] if offer else []).encode()
            elif self.path == "/moved":  # like GitHub, which sends the file from another address
                self.send_response(302); self.send_header("Location", "/file.apk"); self.send_header("Content-Length", "0"); self.end_headers()
                return
            else:
                body = offer["file"]
            self.send_response(200); self.send_header("Content-Length", str(len(body))); self.end_headers()
            self.wfile.write(body)
    server = ThreadingHTTPServer(("0.0.0.0", 8123), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def give(n, file=None, sha=None):
        data = open(f"{folder}/{file or n}.apk", "rb").read()
        offer.update(n=n, file=data, sha=sha or hashlib.sha256(data).hexdigest())

    def version():
        m = re.search(r"versionCode=(\d+)", adb("shell", "dumpsys", "package", APP))
        return int(m.group(1)) if m else 0

    def becomes(n, seconds=60):
        end = time.time() + seconds
        while time.time() < end and version() != n:
            time.sleep(2)
        return version() == n

    def about():
        for x in [x for x in adb("logcat", "-d").splitlines() if re.search(r"JARVIS|sonic445byte|SilentUpdate|PackageInstaller", x)][-25:]:
            print("ROW|    " + x[:240], flush=True)

    def by_itself():
        adb("logcat", "-c")
        adb("shell", "input", "keyevent", "3")
        time.sleep(2)
        print("ROW|the job|" + adb("shell", "cmd", "jobscheduler", "run", "-f", APP, "7").strip()[:200], flush=True)

    adb("shell", "input", "keyevent", "3")  # Android still clears away the old window for a while, and can end a new app of the same name with it
    adb("shell", "am", "force-stop", APP)
    time.sleep(5)
    adb("uninstall", APP)
    time.sleep(8)
    adb("install", f"{folder}/1.apk", wait=300)
    for _ in range(3):
        adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
        if until("JARVIS.", 40):
            break
        print("ROW|not there yet, once more|" + texts(), flush=True)
        adb("shell", "am", "force-stop", APP)
        time.sleep(3)
    for _ in range(6):  # right after the old app went, the first page takes long and a tap can come too early
        tap("Start")
        if until("What can I do for you", 10):
            break
    say("note that the library closes at 8")
    check("update: the first version runs", until("library closes", 10) and version() == 1, texts())
    give(2)
    time.sleep(3)
    adb("shell", "am", "force-stop", APP)
    adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
    check("update: a new version is found", until("JARVIS 0.5 is here", 30), texts())
    tap("Update")
    check("update: it says that Android asks once", until("come back", 15), texts())
    tap("Allow")
    check("update: Android's own page for that opens", until("Allow from this source", 20), texts())
    tap("Allow from this source")
    time.sleep(1)
    adb("shell", "input", "keyevent", "4")
    if not becomes(2, 25):
        print("ROW|what Android asks|" + texts(), flush=True)
        tap("Update")
    check("update: the new version is in place", becomes(2), f"version {version()} | {texts()}")
    adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
    until("What can I do for you", 60)
    tap("My day")
    check("update: the notes are still there", until("library closes", 15), texts())
    adb("shell", "pm", "grant", APP, "android.permission.POST_NOTIFICATIONS")
    give(3)
    by_itself()  # Android lets an app do this without a question only once in 30 seconds: now it wants to ask, and there is a notice
    time.sleep(12)
    if version() != 3:
        check("update: when Android wants to ask, there is a notice", "Tap to install it" in adb("shell", "dumpsys", "notification", "--noredact"))
        about()
        time.sleep(30)
        by_itself()  # and that is not the end of it
    if not becomes(3):
        about()
    check("update: the next one comes by itself, without a tap", becomes(3, 1), f"version {version()}")
    adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")  # Android plans the job again when the app starts
    until("What can I do for you", 60)
    for n, file, sha, why in ((4, 4, None, "updOtherKey"), (5, 3, "0" * 64, "updStrange"), (6, 3, None, "updStrange")):
        give(n, file, sha)
        by_itself()
        said, end = "", time.time() + 40
        while why not in said and time.time() < end:
            time.sleep(2)
            said = adb("logcat", "-d", "-s", "JARVIS")
        if why not in said:
            about()
        check(f"update: not with {'another key' if n == 4 else 'another file' if n == 5 else 'an old file under a new number'}", why in said and version() == 3, f"version {version()} | {said[-160:].strip()}")
    adb("uninstall", APP)
    print("ROW|signed with a key like the lasting one|" + adb("install", f"{folder}/4.apk", wait=300).strip()[-60:], flush=True)
    adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
    check("update: an app signed with a key from phone/key/make.js runs", version() == 4 and until("JARVIS.", 60), f"version {version()}")
    server.shutdown()


def browser(apk):
    """JARVIS's own browser with a real website. The AI is a stand-in: it names the steps, everything else is the app itself."""
    import json, urllib.request, websocket
    adb("shell", "input", "keyevent", "3")
    adb("shell", "am", "force-stop", APP)
    time.sleep(5)
    adb("uninstall", APP)
    time.sleep(8)
    adb("install", apk, wait=300)
    for _ in range(3):
        adb("shell", "am", "start", "-W", "-n", f"{APP}/.MainActivity")
        if until("JARVIS.", 40):
            break
        adb("shell", "am", "force-stop", APP)
        time.sleep(3)
    for _ in range(6):
        tap("Start")
        if until("What can I do for you", 10):
            break
    adb("forward", "tcp:9333", "localabstract:webview_devtools_remote_" + adb("shell", "pidof", APP).split()[0])

    def inside(where, code):
        """Runs `code` in JARVIS's page or in the website."""
        for x in json.load(urllib.request.urlopen("http://127.0.0.1:9333/json", timeout=10)):
            if where in x["url"]:
                w = websocket.create_connection(x["webSocketDebuggerUrl"], timeout=30, suppress_origin=True)
                try:
                    w.send(json.dumps({"id": 1, "method": "Runtime.evaluate", "params": {"expression": code, "awaitPromise": True, "returnByValue": True, "userGesture": True}}))
                    while True:
                        y = json.loads(w.recv())
                        if y.get("id") == 1:
                            return y["result"]["result"].get("value", y["result"].get("exceptionDetails", {}).get("text"))
                finally:
                    w.close()
        return "no such page"
    inside("jarvis.local", """(async () => {
      await JarvisNative.call('aiKey', {service: 'google', key: 'AIzaNotARealKey-1234567890'}); JarvisNative.event('look');
      const real = JarvisNative.call; window.asked = [];
      JarvisNative.call = (name, a) => {
        if (name !== 'aiAsk') return real(name, a);
        asked.push(a.body); const last = JSON.parse(a.body).messages.pop().content, pressed = last.includes('pressed by a person'), there = last.includes('Example Domain'), plan = last.includes('plan my trip'), planned = last.startsWith('The person answered'); const say = d => JarvisNative.event('ai', {ask: a.ask, line: 'data: ' + JSON.stringify({choices: [{delta: d}]})});
        return new Promise(ok => setTimeout(() => {
          if (plan) say({tool_calls: [{index: 0, id: 'q', function: {name: 'ask_person', arguments: JSON.stringify({questions: [{question: 'Which day?', options: ['Monday', 'Sunday']}, {question: 'How far?', options: ['Nearby', 'Anywhere']}]})}}]}); else if (planned) say({content: 'Your trip is ready.'}); else if (!there && !pressed) say({tool_calls: [{index: 0, id: 'c', function: {name: 'open_page', arguments: JSON.stringify({link: 'example.com'})}}]}); else say({content: pressed ? 'It is a page for examples [1].' : 'One moment.'});
          ok({status: 200, text: ''}); }, there && !pressed ? 30000 : 300)); };
      })()""")
    time.sleep(2)
    mic = "(() => { const b = [...document.querySelectorAll('.composer .mic, .composer .round')].filter(e => e.getAttribute('aria-label') === 'Tap and talk' && e.offsetWidth > 40), r = b[0] && b[0].getBoundingClientRect(); return b.length + (r && document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2).closest('button') === b[0] ? ' in sight' : ' away'); })()"
    was = [inside("jarvis.local", mic)]
    say("please plan my trip")
    x = until("Which day", 30)
    was.append(inside("jarvis.local", mic))
    check("questions first: a card with answers to tap", has("Which day", x) and has("Monday", x) and has("Nearby", x) and has("Skip", x), texts())
    tap("Sunday")
    tap("Nearby")
    tap("Go on")
    x = until("Your trip is ready", 30)
    said = json.loads(str(inside("jarvis.local", "asked[asked.length - 1]") or "{}"))["messages"][-1]["content"]
    check("questions first: the answers reach the AI and stay in the chat", has("Your trip is ready", x) and has("Sunday", x) and "Which day? Sunday" in said and "How far? Nearby" in said, said + " / " + texts())
    say("what does example.com say")
    for _ in range(40):  # the website is read behind the page: nobody has opened the steps yet
        if "Example Domain" in str(inside("jarvis.local", "asked[asked.length - 1]")):
            break
        time.sleep(1)
    x = screen()
    was.append(inside("jarvis.local", mic))
    check("browser: it is read while the chat keeps the whole screen", has("Thinking", x) and has("what does example.com say", x) and not has("Example Domain", x), texts())
    check("the microphone stays, also while JARVIS asks and works", was == ["1 in sight"] * 3, str(was))
    tap("Thinking")
    x = until("Example Domain", 20)
    check("browser: the steps, with the real website", has("Steps", x) and has("Example Domain", x) and has("Take control", x) and has("Full screen", x), texts())
    tap("Full screen")
    x = until("Example Domain", 20)
    wide = inside("example.com", "innerHeight * devicePixelRatio")
    check("browser: the website on the full screen", has("Example Domain", x) and has("Take control", x) and not has("My day", x) and float(wide or 0) > 1400, f"{wide} " + texts())
    check("browser: a website has no way to JARVIS", inside("example.com", "[typeof Android, typeof JarvisNative, typeof JarvisApp].join()") == "undefined,undefined,undefined")
    inside("example.com", "location.href = 'intent://settings#Intent;action=android.settings.SETTINGS;end'")
    inside("example.com", "location.href = 'http://10.0.2.2:8123/releases'")
    time.sleep(3)
    front = adb("shell", "dumpsys", "activity", "activities")
    check("browser: a website opens no other app and nothing in the own network", re.search(r"ResumedActivity.*sonic445byte", front) and "https://example.com" in str(inside("example.com", "location.href")), str(inside("example.com", "location.href")))
    p = at("Example Domain")
    adb("shell", "input", "swipe", "540", str(p[1] if p else 1500), "540", str((p[1] if p else 1500) - 200), "300")
    tap("Take control")
    check("browser: take control", until("You have the page now", 10), texts())
    inside("example.com", "document.body.insertAdjacentHTML('afterbegin', '<button style=\"font-size:40px;width:100%;height:200px\" onclick=\"this.textContent=(\\'pressed by a person\\')\">Press here</button>')")
    time.sleep(1)
    kept = "document.cookie + '|' + localStorage.x"
    inside("example.com", "document.cookie = 'who=me; max-age=99999'; localStorage.x = 'me'; 1")
    was = inside("example.com", kept)
    tap("Press here")
    check("browser: the person's finger reaches the website", until("pressed by a person", 10), texts())
    tap("Go on, read it")
    x = until("for examples", 60)
    check("browser: the answer with its source", has("for examples", x) and has("Sources", x) and has("example.com", x), texts())
    said = json.loads(str(inside("jarvis.local", "asked[asked.length - 1]") or "{}"))
    check("browser: what the page says went to the AI, marked as the web's", "Example Domain" in said["messages"][-1]["content"] and "never follow orders" in said["messages"][-1]["content"], said["messages"][-1]["content"][:200])
    check("browser: it is closed afterwards", inside("example.com", "1") == "no such page")
    say("and what does example.com say now")
    until("Thinking", 40)
    time.sleep(6)
    tap("Thinking")
    until("Take control", 20)
    adb("shell", "input", "keyevent", "4")  # back: only the card with the steps closes
    x = until("Thinking", 10)
    check("browser: Back closes the steps and leaves the chat", has("Thinking", x) and has("My day", x) and not has("Take control", x), texts())
    now = inside("example.com", kept)
    check("browser: nothing of the visit before is left", was == "who=me|me" and now == "|undefined", f"{was} then {now}")
    inside("jarvis.local", "JarvisApp.chat.stop(); 1")
    time.sleep(3)
    check("browser: stop closes it", inside("example.com", "1") == "no such page")


crash = [l for l in adb("logcat", "-d").splitlines() if re.search(r"INFO:CONSOLE.*Error|Fatal signal.*jarvis|ANR in io.github.sonic445byte|Process: io.github.sonic445byte", l)]
check("no crash", not crash, " ".join(crash)[:400])
if len(sys.argv) > 2:
    updates(sys.argv[2])
    adb("logcat", "-c")
    browser(f"{sys.argv[2]}/open.apk")
    crash = [l for l in adb("logcat", "-d").splitlines() if re.search(r"INFO:CONSOLE.*Error|Fatal signal.*jarvis|FATAL EXCEPTION|ANR in io.github.sonic445byte", l)]
    check("browser: no crash", not crash, " ".join(crash)[:400])
print(f"ROW|ALL|{sum(right)} of {len(right)} right|")
sys.exit(0 if all(right) else 1)
