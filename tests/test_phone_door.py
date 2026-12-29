"""What the paired phone may see, answer and order, and "take control". The line itself is in test_phone_link.py."""
import sys
import time
from pathlib import Path
from types import SimpleNamespace as NS

import pytest

import jarvis
from AgentCore import agent_loop, halt
from AgentCore.command_router import CommandRouter
from AgentCore.intent_router import IntentRouter
from AgentCore.phone_link import companion, control, door
from AgentCore.remote.gate import NOT_FROM_A_PHONE, Busy
from AgentCore.skills import my_phone
from AgentCore.skills.base import SkillResult


@pytest.fixture(autouse=True)
def _nothing_told():
    halt.forget()
    yield
    halt.forget()
    companion.current = None


def _until(what, seconds=5):
    end = time.time() + seconds
    while time.time() < end:
        if what():
            return True
        time.sleep(0.01)
    return False


class Phone:
    """What arrives on the phone."""

    def __init__(self, act=lambda i: (True, True, ""), skill=lambda t: (True, True, "")):
        self.got, self.ran, self.written = [], [], []

        def action(i):
            self.ran.append(i.action + " " + i.target)
            return act(i)

        def run(t):
            self.ran.append(t)
            return skill(t)
        self.stops = 0
        self.door = door.Door(lambda m: self.got.append(m) or True, IntentRouter(CommandRouter()), action, run, lambda *a: self.written.append(a), stop=self._stop)

    def _stop(self):
        self.stops += 1

    def order(self, text):
        self.got.clear()
        self.door.heard({"order": text})
        assert _until(lambda: any("done" in m or m.get("ask") for m in self.got)), self.got
        return self.last

    @property
    def last(self):
        return next(m for m in reversed(self.got) if "done" in m or m.get("ask"))

    @property
    def text(self):
        return " | ".join(str(m) for m in self.got)


# ------------------------------------------------------------ orders
def test_it_opens_an_app_and_says_when_it_is_done():
    p = Phone()
    assert p.order("open notepad") == {"done": {"ok": True, "text": "It's open."}} and p.ran == ["open_app notepad"]
    assert {"state": {"mood": "work", "text": ""}} in p.got and _until(lambda: p.got[-1] == {"state": {"mood": "sleep", "text": ""}} or p.got[-2] == {"state": {"mood": "sleep", "text": ""}})
    assert ("open_app", "asked from the paired phone", True) in p.written


def test_a_reminder_asks_on_the_phone_first_and_a_late_yes_is_nothing():
    p = Phone()
    ask = p.order("remind me to drink water at 5 pm")["ask"]
    assert ask["here"] and ask["text"] == "Do this at the PC: remind me to drink water at 5 pm?" and not p.ran
    p.door.heard({"answer": {"id": "another", "yes": True}})
    time.sleep(0.1)
    assert not p.ran
    p.door.heard({"answer": {"id": ask["id"], "yes": True}})
    assert _until(lambda: any("done" in m for m in p.got)) and p.last["done"] == {"ok": True, "text": "The reminder is set."}
    assert p.ran == ["remind me to drink water at 5 pm"] and {"ask": None} in p.got
    p.door.heard({"answer": {"id": ask["id"], "yes": True}})  # tapped twice
    time.sleep(0.1)
    assert len(p.ran) == 1
    no = p.order("close notepad")["ask"]
    p.door.heard({"answer": {"id": no["id"], "yes": False}})
    assert _until(lambda: any("done" in m for m in p.got)) and p.last["done"] == {"ok": False, "text": "Okay, I didn't do it."} and len(p.ran) == 1


@pytest.mark.parametrize("order", ["send hello to rahul on whatsapp", "type paracetamol 500 in notepad", "read my unread whatsapp messages", "delete the file report", "bed 14 has left",
                                   "discharge board", "write code for a calculator", "press submit", "search youtube for anatomy", "open whatsapp and send hello to rahul", "pair my phone",
                                   "switch to auto mode", "forget my phone", "যা ইচ্ছে করো", "lock", "123456", "/pair 12345678"])
def test_everything_else_waits_for_the_pc(order):
    p = Phone()
    said = p.order(order)["done"]
    assert not p.ran and said == {"ok": False, "text": NOT_FROM_A_PHONE}


def test_someone_at_the_pc_comes_first_and_one_order_at_a_time():
    def busy(i):
        raise Busy()
    assert "Someone is using JARVIS" in Phone(busy).order("open notepad")["done"]["text"]
    slow = Phone(lambda i: time.sleep(0.4) or (True, True, ""))
    slow.door.heard({"order": "open notepad"})
    assert _until(lambda: slow.ran)
    assert slow.order("open calculator")["done"] == {"ok": False, "text": "I'm still busy with your last order."}


# ------------------------------------------------------------ what it sees
def test_it_sees_the_work_but_nothing_about_a_patient():
    p = Phone()
    p.door.state("think")
    p.door.step(2, 3, "open youtube")
    p.door.state("speak")
    assert p.got[-2:] == [{"state": {"mood": "work", "text": "2/3: open youtube"}}, {"state": {"mood": "speak", "text": "2/3: open youtube"}}]
    p.door.done("All 3 steps are done, and each one was checked.", True)
    p.door.state("sleep")
    assert p.got[-2:] == [{"done": {"ok": True, "text": "All 3 steps are done, and each one was checked."}}, {"state": {"mood": "sleep", "text": ""}}]
    p.got.clear()
    p.door.step(1, 2, "search google for metformin 500 mg for bed 12")
    p.door.done("Step 1 didn't work: Ramesh Kumar in bed 12 has a fever", False)
    p.door.ask("Step 2: search for Sita Devi's potassium of 6.1. Go ahead? Say yes or no.", True)
    assert "metformin" not in p.text and "Ramesh" not in p.text and "Sita" not in p.text and door.KEPT in p.text
    assert p.got[-1]["ask"]["here"] is False
    p.door.heard({"answer": {"id": p.got[-1]["ask"]["id"], "yes": True}})
    assert p.door.reply() is None


def test_a_question_that_belongs_to_the_pc_shows_no_words():
    p = Phone()
    p.door.ask("Send 'I'll be late' to Rahul on WhatsApp? Say yes or no.", False)
    assert p.got[-1]["ask"]["text"] == door.AT_THE_PC and "Rahul" not in p.text
    p.door.look()  # a phone that connects now sees it too
    assert p.got[-1]["ask"]["text"] == door.AT_THE_PC
    p.door.asked()
    assert p.got[-1] == {"ask": None}
    p.door.asked()
    assert p.got.count({"ask": None}) == 1


def test_stop_reaches_jarvis_and_is_a_no():
    p = Phone()
    p.door.ask("Open youtube? Say yes or no.", True)
    p.door.heard({"stop": True})
    assert p.stops == 1 and p.door.reply() == "no"


def test_rubbish_from_a_phone_does_nothing():
    p = Phone()
    for m in ({}, {"order": 5}, {"order": ""}, {"answer": "yes"}, {"answer": {}}, {"tap": [1]}, {"control": 1}, {"look": 0}, {"order": "x" * 5000}):
        p.door.heard(m)
    time.sleep(0.2)
    assert not p.ran


# ------------------------------------------------------------ JARVIS itself
def _service(p, hears=()):
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s._running, s._state_lock, s.state = True, __import__("threading").Lock(), jarvis.JarvisState.SLEEP
    s._last_activity, s._last_said, s.said = 0, "", []
    s._phone = NS(door=p.door, here=lambda: p.door.wait_for_phone())
    left = list(hears)

    class Ear:
        waited = []

        def listen_once(self, timeout=5.0, answer=False):
            self.waited.append(timeout)
            if left:
                return left.pop(0)
            end = time.time() + (2 if timeout > 8 else 0.1)
            while time.time() < end:
                got = p.door.reply()
                if got:
                    return got
                time.sleep(0.01)
            return None
    s._stt = Ear()
    s._stt.waited = []
    s._speak_in_turn = s.said.append
    s._odav = None
    s._router = NS(skills=NS(run=lambda t: SkillResult(f"I did: {t}")))
    s._try_start_menu = lambda text: (setattr(s, "_start_menu_out", NS(ok=True, verified=True)), setattr(s, "_start_menu_reply", "It's open."))[0] is None
    return s


def _step(text, kind, tool=agent_loop.START_MENU):
    return agent_loop.Step(tool=tool, text=text, action_class=kind, runs_alone_later=False)


def test_a_yes_on_the_phone_starts_a_job_at_the_pc():
    p = Phone()
    s = _service(p)
    plan = agent_loop.Plan("goal", [_step("open youtube", agent_loop.OPEN), _step("open notepad", agent_loop.OPEN)])

    def press_yes():
        assert _until(lambda: p.door._ask)
        p.door.heard({"answer": {"id": p.door._ask["id"], "yes": True}})
    __import__("threading").Thread(target=press_yes, daemon=True).start()
    said = s._run_plan(plan)
    assert said.startswith("All 2 steps") and s._stt.waited == [door.ANSWER_WITHIN]
    assert p.last == {"done": {"ok": True, "text": said}}
    assert list(dict.fromkeys(m["state"]["text"] for m in p.got if m.get("state", {}).get("mood") == "work" and m["state"]["text"])) == ["1/2: open youtube", "2/2: open notepad"]


def test_a_message_waits_for_the_pc_and_its_words_stay_there():
    p = Phone()
    s = _service(p, hears=["yes"])
    plan = agent_loop.Plan("goal", [_step("open whatsapp", agent_loop.OPEN), _step("send I love you to Rahul on whatsapp", agent_loop.MESSAGE_PEOPLE)])
    said = s._run_plan(plan)
    assert "not step 2" in said and s._stt.waited == [8.0, 8.0]
    assert "Rahul" not in p.text and "love" not in p.text and p.last["done"] == {"ok": False, "text": "The job stopped before its end. Please look at the PC."}
    assert {"state": {"mood": "work", "text": "1/2: open whatsapp"}} in p.got


@pytest.mark.parametrize("step, answer, show", [
    (_step("press delete in ward app", agent_loop.SETTING, "skill:app_press"), False, False), (_step("forget everything about me", agent_loop.SETTING, "skill:about_forget"), False, False),
    (_step("pair my phone", agent_loop.SETTING, "skill:my_phone"), False, False), (_step("what is holding bed 4", agent_loop.READ_ONLY, "skill:board_held"), False, False),
    (_step("set volume to 30", agent_loop.SETTING, "skill:volume_set"), True, True), (_step("remind me at 5 pm to eat", agent_loop.SETTING, "skill:reminders"), True, True),
    (_step("type hello in notepad", agent_loop.LOCAL_WRITE, "adapter:text_editor.send_message"), False, True), (_step("close notepad", agent_loop.CLOSE, "adapter:text_editor.close_app"), True, True),
    (_step("read my unread mails", agent_loop.READ_MESSAGES, "adapter:gmail.read_unread"), False, False), (_step("calculate 5 plus 5", agent_loop.OTHER, "adapter:calculator.calculate"), False, False)])
def test_a_job_is_no_way_around_the_list_of_what_a_phone_may_do(step, answer, show):
    """Review B1: "open notepad and then press delete in ward app" could be approved on the phone."""
    assert (door.may_answer(step), door.may_show(step)) == (answer, show)
    p = Phone()
    s = _service(p, hears=["yes", "no"])
    s._run_plan(agent_loop.Plan("goal", [_step("open youtube", agent_loop.OPEN), step]))
    asks = [m["ask"] for m in p.got if m.get("ask")]
    assert asks[0]["here"] is show and all(a["here"] is answer for a in asks[1:])
    if not show:
        assert step.text not in p.text


@pytest.mark.parametrize("order", ["press delete in ward app", "forget everything about me", "pair my phone"])
def test_the_real_steps_of_such_a_job(order):
    plan = agent_loop.plan(f"open notepad and then {order}", IntentRouter(CommandRouter()))
    assert plan is None or not plan.ok or not door.may_answer(plan.steps[-1])


def test_a_new_order_puts_the_open_question_away():
    p = Phone(skill=lambda t: (True, True, "24 degrees"))
    assert p.order("close notepad")["ask"]["here"]
    assert p.order("weather in kolkata")["done"] == {"ok": True, "text": "24 degrees"} and {"ask": None} in p.got and p.ran == ["weather in kolkata"]


def test_without_a_phone_everything_is_as_before():
    s = _service(Phone(), hears=["yes"])
    s._phone = None
    assert s._run_plan(agent_loop.Plan("goal", [_step("open youtube", agent_loop.OPEN)])).startswith("All 1") and s._stt.waited == [8.0]


def test_a_phone_in_trouble_never_stops_jarvis():
    s = _service(Phone(), hears=["yes"])

    class Broken:
        def __getattr__(self, name):
            raise RuntimeError("no")
    s._phone = NS(door=Broken(), here=lambda: False)
    s._set_state(jarvis.JarvisState.THINK)
    s._tell_phone("done", "x", True)
    assert s.state == jarvis.JarvisState.THINK


# ------------------------------------------------------------ pairing by voice
def test_pairing_begins_with_a_yes_at_the_pc_and_the_code_is_only_on_the_screen(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("JARVIS_PHONE_KEY", __import__("base64").b64encode(b"\x07" * 32).decode())
    shown, told, written = [], [], []
    monkeypatch.setattr(companion, "show_on_screen", lambda title, text: shown.append(text))
    c = companion.Companion(IntentRouter(CommandRouter()), None, None, lambda *a: written.append(a), told.append, folder=tmp_path, port=0)
    assert not c._listening  # nothing listens in the Wi-Fi before a phone was paired
    skills = {x.name + str(i): x for i, x in enumerate(my_phone.make_skills())}

    def say(text):
        for x in skills.values():
            m = x.match(text)
            if m:
                return x.handler(m, text)
    assert say("is my phone connected?").text.startswith("No phone is paired")
    first = say("pair my phone")
    assert first.text.endswith("Say yes or no.") and first.confirm and not shown and not c._listening
    said = first.confirm()
    code = "".join(shown[0].split("code:")[1].split("It works")[0].split())
    assert said.ok and len(code) == 16 and c._listening
    everywhere = said.text + str(written) + capsys.readouterr().out
    assert code not in everywhere and code[:4] not in said.text
    c.server.keys.add("Ayan's phone")
    assert "It takes the place of Ayan's phone" in say("connect my new phone to jarvis").text
    assert say("which phone is connected").text == "Ayan's phone is paired, and it is not connected right now."
    assert say("forget my phone").text.startswith("Okay") and not c._listening and not c.phone()
    c._paired("Someone's phone")
    assert "If that wasn't you" in told[0]
    for other in ("connect my phone call to the ward", "pair my headphones", "forget my phone number", "remove the phone icon"):
        assert say(other) is None, other


def test_a_paired_phone_is_found_again_after_a_restart(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_PHONE_KEY", __import__("base64").b64encode(b"\x07" * 32).decode())
    c = companion.Companion(None, None, None, lambda *a: None, folder=tmp_path, port=0)
    c.server.keys.add("x")
    again = companion.Companion(None, None, None, lambda *a: None, folder=tmp_path, port=0)
    assert again._listening
    again.stop()


# ------------------------------------------------------------ take control
class Desk(control.Screen):
    def __init__(self):
        self.now, self.did, self.shots, self.words = (7, "chrome.exe", "Sign in", (100, 50, 1100, 850)), [], 0, "User name\nPassword\nI'm not a robot"

    def front(self):
        return self.now

    def page(self, window):
        if isinstance(self.words, Exception):
            raise self.words
        left, top, right, bottom = self.now[3]
        return self.words, (left - 5, top + 80, right, bottom + 9)  # below the bar; a page can reach over the edge

    def picture(self, box):
        self.shots += 1
        return b"jpg" + str(self.now[2]).encode()

    in_page = True

    def types_into(self, page):
        return self.in_page

    def tap(self, x, y):
        self.did.append((x, y))

    def scroll(self, x, y, steps):
        self.did.append(("scroll", x, y, steps))

    def key(self, name):
        self.did.append(name)

    def write(self, text):
        self.did.append("wrote " + text)


@pytest.fixture
def desk(monkeypatch):
    monkeypatch.setattr(control, "EVERY", 0.02)
    d, got, written = Desk(), [], []
    c = control.Control(lambda m: got.append(m) or True, lambda jpeg, about: got.append((jpeg, about)), lambda *a: written.append(a), screen=d)
    d.c, d.got, d.written = c, got, written
    yield d
    c.end("test")


def test_he_sees_the_browser_and_taps_where_he_pointed(desk):
    desk.c.heard({"tap": [0.5, 0.5]})
    assert not desk.did  # not before he took control
    desk.c.heard({"control": "start"})
    assert _until(lambda: desk.got) and desk.got[0] == (b"jpgSign in", {"w": 1000, "h": 720})  # without the bar
    desk.c.heard({"type": "too early"})
    desk.c.heard({"tap": [0.25, 0.5], "right": True})
    desk.c.heard({"type": "my secret word"})
    desk.c.heard({"key": "enter"})
    desk.c.heard({"scroll": -3})
    for key in ("f4", "tab", "", 5):
        desk.c.heard({"key": key})
    assert desk.did == [(350, 490), "wrote my secret word", "enter", ("scroll", 600, 490, -3)]
    assert _until(lambda: desk.shots > 5) and len(desk.got) == 1  # the same picture is sent once
    desk.in_page = False  # the address bar has the keys
    desk.c.heard({"type": "file:///C:/"})
    desk.c.heard({"key": "enter"})
    assert len(desk.did) == 4
    desk.c.heard({"control": "end"})
    assert _until(lambda: desk.got[-1] == {"picture": {"held": "Control is over."}})
    desk.c.heard({"tap": [0.25, 0.5]})
    assert len(desk.did) == 4 and "secret" not in str(desk.written) and [w[1] for w in desk.written] == ["the owner took control from the paired phone", "ended: handed back"]


@pytest.mark.parametrize("front, held", [((8, "notepad.exe", "x", (0, 0, 9, 9)), control.NOT_A_BROWSER), ((8, "chrome.exe", "Ramesh Kumar, bed 12, creatinine 3.1", (0, 0, 99, 99)), control.PATIENT),
                                         ((0, "", "", (0, 0, 0, 0)), control.NOT_A_BROWSER), ((8, "chrome.exe: #32770", "Open", (0, 0, 99, 99)), control.NOT_A_BROWSER)])
def test_no_other_window_and_no_patient(desk, front, held):
    desk.now = front
    desk.c.heard({"control": "start"})
    assert _until(lambda: desk.got) and desk.got == [{"picture": {"held": held}}] and not desk.shots
    desk.c.heard({"tap": [0.5, 0.5]})
    desk.c.heard({"type": "x"})
    assert not desk.did


@pytest.mark.parametrize("page, held", [("Patient Name: Asha Roy\nUHID 20391\nLogout", control.PATIENT), ("Ward list\nDate of admission\nDiagnosis\nLogout", control.PATIENT),
                                        ("Bed 12  Sita Devi  K 6.1", control.PATIENT), ("रोगी का नाम: आशा", control.PATIENT), ("Rahul Das 45 M creatinine 6.1 potassium 5.9", control.PATIENT), ("Rahul Das - Lab results - Haemoglobin 6", control.PATIENT), ("Asha Roy, 62 / F, chest pain", control.PATIENT), ("", control.UNREADABLE), (OSError("no"), control.UNREADABLE)])
def test_the_words_of_the_page_are_read_before_it_is_shown(desk, page, held):
    desk.words = page
    desk.c.heard({"control": "start"})
    assert _until(lambda: desk.got) and desk.got == [{"picture": {"held": held}}] and not desk.shots
    desk.c.heard({"tap": [0.5, 0.5]})
    assert not desk.did


def test_a_page_that_changes_is_read_again(desk, monkeypatch):
    monkeypatch.setattr(control, "READ_AGAIN", 0.05)
    desk.c.heard({"control": "start"})
    assert _until(lambda: desk.shots)
    desk.words = "Patient ID 5521"  # the same title, another page
    assert _until(lambda: desk.got[-1] == {"picture": {"held": control.PATIENT}})
    desk.now, desk.words = (7, "chrome.exe", "News", (100, 50, 1100, 850)), "Cricket: India won by 5 wickets"
    assert _until(lambda: desk.got[-1] == (b"jpgNews", {"w": 1000, "h": 720}))


@pytest.mark.parametrize("page", ["Verify you are human by completing the action below", "Sign in to NRCES\nEmail\nPassword\nForgot password?", "Dengue: symptoms, diagnosis and treatment - WHO",
                                  "Harrison's Internal Medicine\nChapter 12\nDiagnosis of anaemia", "Ward number plates and wooden beds, 12 designs", "Book a hotel: 2 beds, 1 room", "100 m sprint: 9.58 s\nMen / Women\n5 km", "Harry Potter and the 7 Horcruxes, 1.5k reviews, K 12 education"])
def test_ordinary_pages_are_shown(page):
    from AgentCore import stays_here
    assert not stays_here.a_record(page)


def test_a_window_that_came_in_between_gets_no_tap(desk, monkeypatch):
    monkeypatch.setattr(control, "EVERY", 1.0)
    desk.c.heard({"control": "start"})
    assert _until(lambda: desk.c._seen[0] == 7)
    desk.now = (9, "chrome.exe", "Pay now", (100, 50, 1100, 850))
    desk.c.heard({"tap": [0.5, 0.5]})
    desk.now = (7, "chrome.exe", "Sign in", (200, 50, 1200, 850))  # it was moved
    desk.c.heard({"tap": [0.5, 0.5]})
    assert not desk.did
    assert _until(lambda: desk.c._seen == (7, (200, 130, 1200, 850)))
    desk.c.heard({"tap": [0.5, 0.5]})
    assert desk.did == [(700, 490)]


def test_escape_at_the_pc_ends_it(desk):
    desk.c.heard({"control": "start"})
    assert _until(lambda: desk.got)
    halt.tell("Escape")
    assert _until(lambda: not desk.c.on) and "ended: Escape at the PC" in str(desk.written)
    desk.c.heard({"tap": [0.5, 0.5]})
    assert not desk.did


def test_it_ends_by_itself(desk):
    clock = [1000.0]
    desk.c._now = lambda: clock[0]
    desk.c.heard({"control": "start"})
    assert _until(lambda: desk.got)
    clock[0] += control.QUIET - 5
    desk.c.heard({"tap": [0.5, 0.5]})
    clock[0] += control.QUIET - 5
    time.sleep(0.1)
    assert desk.c.on
    clock[0] += 10
    assert _until(lambda: not desk.c.on) and "time was up" in str(desk.written)


def test_not_while_jarvis_works(desk):
    desk.c._free = lambda: False
    desk.c.heard({"control": "start"})
    assert not desk.c.on and "working right now" in desk.got[0]["picture"]["held"]


def test_the_phone_leaves(desk):
    def gone(*a):
        raise ConnectionError("gone")
    desk.c._picture = gone
    desk.c.heard({"control": "start"})
    assert _until(lambda: not desk.c.on) and "the phone is gone" in str(desk.written)


# ------------------------------------------------------------ the app's own words
def test_the_app_knows_every_sentence_of_the_pc_in_its_languages():
    """The list in phone/web/words.js (SAID) must follow the sentences here."""
    words = (Path(__file__).resolve().parent.parent / "phone/web/words.js").read_text(encoding="utf-8")
    said = words[words.index("const SAID = {"):words.index("const LANGS")].replace("\\'", "'")
    from AgentCore.remote import gate
    for sentence in (door.KEPT, door.AT_THE_PC, NOT_FROM_A_PHONE, control.NOT_A_BROWSER, control.PATIENT, control.UNREADABLE, *gate._AFTER_A_YES.values(), "It's open.", "It's closed.",
                     "I did it, but I couldn't see for certain that it worked.", "That didn't work. Please look at the PC.", "I'm still busy with your last order.",
                     "Okay, I didn't do it.", "That was too long ago, so I didn't do it. Please ask again.", "JARVIS is here.", "Control is over.",
                     "Someone is using JARVIS at the PC right now, so I didn't do it. Try again in a minute.", "The job stopped before its end. Please look at the PC.",
                     "JARVIS is working right now. Stop it first, or wait until it has finished.", "Okay, I haven't done any of it."):
        assert f"'{sentence}': [" in said, sentence
        where = sum(sentence in f.read_text(encoding="utf-8") for f in (Path(door.__file__), Path(control.__file__), Path(gate.__file__), Path(jarvis.__file__), Path(agent_loop.__file__)))
        assert where, f"nobody says this any more: {sentence}"


@pytest.mark.parametrize("order, minutes", [("remind me to save the file at 11:00 pm", 23 * 60), ("remind me to call home at 12:05 am", 5), ("remind me to drink water at 12:30 pm", 750)])
def test_the_reminder_as_the_app_sends_it_is_understood(order, minutes):
    from datetime import datetime
    from AgentCore.skills import reminders
    what, when, problem = reminders.split_reminder(order.removeprefix("remind me "))
    at = reminders.parse_when(when, datetime(2026, 12, 29, 0, 0))
    assert problem is None and at.hour * 60 + at.minute == minutes and what in ("save the file", "call home", "drink water")


# ------------------------------------------------------------ a real browser on a real Windows
@pytest.mark.skipif(sys.platform != "win32", reason="a real browser window")
def test_take_control_of_a_real_browser(tmp_path):
    import subprocess
    edge = next((p for p in (Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"), Path(r"C:\Program Files\Google\Chrome\Application\chrome.exe")) if p.exists()), None)
    if edge is None:
        pytest.skip("no browser here")
    page = tmp_path / "page.html"
    page.write_text('<!doctype html><meta charset="utf-8"><title>Sign in</title><p>Verify that you are human<textarea style="position:fixed;inset:60px 0 0 0;width:100%;height:100%" '
                    'oninput="document.title=\'got \'+value.replace(/\\n/g,\'/\')"></textarea><b id=p style="position:fixed;right:0"></b>', encoding="utf-8")
    browser = subprocess.Popen([str(edge), "--new-window", page.as_uri(), f"--user-data-dir={tmp_path / 'user'}", "--no-first-run", "--disable-sync", "--force-renderer-accessibility", "--no-default-browser-check", "--disable-features=msEdgeSidebarV2", "--window-size=1000,700"])
    subprocess.run(["taskkill", "/F", "/IM", "openwith.exe"], capture_output=True)  # another test may leave "How do you want to open this?" in front
    got, written, screen = [], [], control.Screen()

    def in_front():
        if screen.front()[2].startswith("Sign in"):
            return True
        from pywinauto import Desktop
        for w in Desktop(backend="win32").windows(title_re="Sign in.*", class_name="Chrome_WidgetWin_1"):
            w.set_focus()
        time.sleep(0.5)
        return False
    c = control.Control(lambda m: got.append(m) or True, lambda jpeg, about: got.append((jpeg, about)), lambda *a: written.append(a), screen=screen)
    try:
        assert _until(in_front, 40), screen.front()
        c.heard({"control": "start"})
        pictures = lambda: [g for g in got if isinstance(g, tuple)]  # noqa: E731
        began = time.time()
        assert _until(pictures, 25), (got, c._read)
        print(f"first picture after {time.time() - began:.1f} s, {len(pictures()[0][0])} bytes")
        assert pictures()[0][0][:2] == b"\xff\xd8" and pictures()[0][1]["w"] > 300
        whole, part = screen.front()[3], c._seen[1]
        print(f"the window is {whole}, its page {part}")
        assert part[1] > whole[1] + 40  # without the bar
        c.heard({"tap": [0.5, 0.6]})
        time.sleep(0.5)
        c.heard({"type": "Abc é ক 12x"})
        c.heard({"key": "backspace"})
        assert _until(lambda: screen.front()[2].startswith("got Abc é ক 12"), 10), screen.front()
        assert _until(lambda: c._read[0][1] == screen.front()[2] and c._seen[0], 15)  # the title changed: it was read again
        c.heard({"key": "enter"})
        assert _until(lambda: "12/" in screen.front()[2], 10), screen.front()
        import pyautogui
        pyautogui.hotkey("ctrl", "l")
        time.sleep(1)
        assert not screen.types_into(c._seen[1] if c._seen[0] else part)
        c.heard({"type": "zzz"})
        c.heard({"tap": [0.5, 0.6]})
        time.sleep(0.5)
        assert screen.types_into(part) and "zzz" not in screen.front()[2]
        page.write_text("<!doctype html><title>Records</title><p>Patient name: Asha Roy", encoding="utf-8")
        pyautogui.press("f5")
        assert _until(lambda: got[-1] == {"picture": {"held": control.PATIENT}}, 25), [g for g in got if isinstance(g, dict)]
    finally:
        c.end("test")
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(browser.pid)], capture_output=True)
