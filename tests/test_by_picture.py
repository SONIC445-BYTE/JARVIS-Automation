"""Pressing by picture (tier 2). The readers are PaddleOCR's real models where
they are installed; the window is a drawn picture, so every test runs anywhere."""
import subprocess
import sys
from types import SimpleNamespace

import pytest

np = pytest.importorskip("numpy")
cv2 = pytest.importorskip("cv2")
from AgentCore.skills import any_app as skill  # noqa: E402
from AgentCore.skills.base import SkillRegistry  # noqa: E402
from platform_adapters import any_app as ui  # noqa: E402
from platform_adapters import by_picture as bp  # noqa: E402

W = 8  # a letter's width; its height is 16


def line(text, x, y):
    return (text, x, y, x + W * len(text), y + 16)


@pytest.mark.parametrize("name,pieces,want", [
    ("save", [line("Save", 0, 0)], 1), ("Save", [line("Save as", 0, 0)], 0), ("save as", [line("Save", 0, 0), line("as", 36, 0)], 1), ("Save", [line("Save", 0, 0), line("as", 36, 0)], 0),
    ("save", [line("Don't save", 0, 0)], 0), ("don't save", [line("Don't save", 0, 0)], 1), ("save", [line("Save", 0, 0), line("Save", 200, 0)], 2),
    ("edit", [line("File", 0, 0), line("Edit", 60, 0), line("View", 120, 0)], 1), ("next patient", [line("Next patient", 0, 0)], 1), ("next patient", [line("Next", 0, 0), line("patient", 0, 40)], 0),
    ("next patient", [line("Nextpatient", 0, 0)], 1), ("save", [line("Saveas", 0, 0)], 0),
    ("", [line("Save", 0, 0)], 0), ("saved", [line("Save", 0, 0)], 0)])
def test_a_name_must_stand_alone(name, pieces, want):
    assert len(bp.places(name, pieces)) == want


def test_two_readers_seeing_the_same_place_is_one_place_and_a_disagreement_is_two():
    assert len(bp.look_for("save", [[line("Save", 0, 0)], [line("Save", 3, 2)]])) == 1
    assert len(bp.look_for("save", [[line("Save", 0, 0)], [line("Save", 200, 0)]])) == 2
    assert len(bp.look_for("save", [[], [line("Save", 200, 0)]])) == 1


@pytest.mark.parametrize("text,secret", [("Enteryourpassword", True), ("OTPsent", True), ("Card number", True), ("CardNo.", True), ("Enter OTP", True), ("one time", True),
                                         ("Enter PIN", True), ("MPIN", True), ("Verification code", True), ("Enter the 6 digit code", True), ("Security code", True), ("Credit card", True), ("Account number", True),
                                         ("Sign in", True), ("EnterPIN", True), ("Entersecuritycode", True), ("Signin", True), ("PIN code 721507", False), ("Expiry date", False), ("Verified by Dr Roy", False),
                                         ("Enter your PIN code", True), ("SIM PIN code", True), ("Enter 4-digit PIN code to confirm", True), ("Card expiry", True), ("Expiry MM/YY", True), ("Name on card", True),
                                         ("Verified by Visa", True), ("Enter the code we sent you", True), ("User ID / Pwd / Login", True), ("EnteryourPINcode", True), ("Pin code: 721507 Jhargram", False),
                                         ("Spinal", False), ("Opinion", False), ("Signing doctor", False), ("Admission card", False), ("Account of illness", False), ("Login: ward4", False), ("ICD code", False),
                                         ("Footprint", False), ("Laptop", False), ("Cardnotes", False), ("Discharge card", False), ("Pupil", False), ("PwD category", False), ("PwDcategory", False), ("PwD certificate no. 12", False), ("Pwd", True), ("Pwd:", True)])
def test_secrets_are_noticed_even_if_the_reader_loses_spaces(text, secret):
    assert bp._asks_a_secret([line("Ward 4", 0, 0), line(text, 0, 40)]) is secret


class Program:
    """A window that draws its own buttons and knows which one was hit."""
    BUTTONS = {"Save": (40, 300), "Save as": (200, 300), "Next patient": (380, 300)}

    def __init__(self):
        self.patient, self.hits, self.clock, self.at, self.title, self.extra, self.dead, self.on_top = "Asha", [], None, (100, 50), "Old Ward Program", "", False, None

    def picture(self):
        img = np.full((400, 600, 3), 235, np.uint8)

        def put(t, x, y, s=.6):
            cv2.putText(img, t, (x, y), cv2.FONT_HERSHEY_SIMPLEX, s, (20, 20, 20), 1, cv2.LINE_AA)
        put(f"Patient {self.patient}, {len(self.hits)} saved", 40, 100)
        put(self.extra, 40, 160)
        if self.clock is not None:
            self.clock += 1
            put(f"12:30:{self.clock:02d}", 480, 30)
        for n, (x, y) in self.BUTTONS.items():
            put(n, x, y)
        return self.at, img

    def click(self, x, y):
        x, y = x - self.at[0], y - self.at[1]
        for n, (l, b) in self.BUTTONS.items():
            if l - 5 <= x <= l + 11 * len(n) + 5 and b - 20 <= y <= b + 8 and not self.dead:
                self.hits.append(n)


class Reader:
    """Reads a Program perfectly, in case the real models aren't installed."""
    def __init__(self, program):
        self.p = program

    def __call__(self, img):
        out = [(n, x, b - 15, x + 11 * len(n), b + 3) for n, (x, b) in self.p.BUTTONS.items()] + [(self.p.patient, 120, 85, 220, 103)]
        return out + ([(self.p.extra, 40, 145, 40 + 11 * len(self.p.extra), 163)] if self.p.extra else [])


@pytest.fixture(params=["real", "perfect"])
def program(request, monkeypatch):
    p = Program()
    if request.param == "real":
        pytest.importorskip("rapidocr_onnxruntime")
    else:
        monkeypatch.setattr(bp, "read_all", lambda img: [Reader(p)(img)])
    p.window = SimpleNamespace(window_text=lambda: p.title, element_info=SimpleNamespace(handle=7, name=p.title, process_id=0), descendants=lambda: [], set_focus=lambda: None)
    p.desktop = SimpleNamespace(windows=lambda: [p.window])
    monkeypatch.setattr(ui, "_desktop", lambda d=None: p.desktop)
    monkeypatch.setattr(ui, "find_window", lambda app, d=None: (p.window, ""))
    monkeypatch.setattr(ui, "process_name", lambda w: "oldward")
    monkeypatch.setattr(bp, "_in_front", lambda w: True)
    monkeypatch.setattr(bp, "_grab", lambda w: p.picture())
    monkeypatch.setattr(bp, "_click", p.click)
    monkeypatch.setattr(bp, "_owner_of_point", lambda x, y: p.on_top or 7)
    monkeypatch.setattr(bp.time, "sleep", lambda s: None)
    real = bp.press
    monkeypatch.setattr(bp, "press", lambda spot: real(spot, wait=0))
    return p


def ask(name):
    return SkillRegistry(skill.make_skills()).run(f"press {name} in Old Ward Program")


def test_it_asks_then_presses_the_right_one_and_sees_the_change(program):
    got = ask("save")
    assert "only" not in got.text and "doesn't tell me that it's a button" in got.text and program.hits == []
    done = got.confirm()
    assert program.hits == ["Save"] and done.ok and done.verified is True
    assert ask("next patient").confirm().ok and program.hits == ["Save", "Next patient"]


@pytest.mark.parametrize("between", ["other patient", "title", "covered", "moved words", "closed"])
def test_nothing_is_pressed_if_anything_changed_since_the_question(program, between):
    got = ask("save")
    if between == "other patient":
        program.patient = "Bimal"
    elif between == "title":
        program.title = "Old Ward Program 2"
    elif between == "covered":
        program.on_top = 99
    elif between == "moved words":
        program.BUTTONS = {**Program.BUTTONS, "Save": (40, 340), "Delete": (40, 300)}
    else:
        program.desktop.windows = lambda: []
    out = got.confirm()
    assert program.hits == [] and not out.ok and out.verified is False


def test_the_window_may_move_and_a_clock_may_run(program):
    program.clock = 0
    got = ask("save")
    program.at = (300, 200)
    out = got.confirm()
    assert program.hits == ["Save"] and out.ok and out.verified is True


def test_no_visible_change_is_not_called_done(program):
    program.dead = True
    out = ask("save").confirm()
    assert out.ok and out.verified is None and "couldn't see anything change" in out.text


@pytest.mark.parametrize("before,after", [("Bed 4", "Bed 5"), ("MRN 100234", "MRN 100284"), ("Asha", "Asna")])
def test_one_changed_digit_is_noticed(program, before, after):  # review of 9de7fa2e, B2
    program.patient = before
    got = ask("save")
    program.patient = after
    out = got.confirm()
    assert program.hits == [] and not out.ok and "changed since I asked" in out.text


def test_a_marked_row_is_noticed_and_a_blinking_cursor_is_not(program, monkeypatch):
    plain = program.picture
    marks = []

    def picture():
        at, img = plain()
        for kind in marks:
            if kind == "row":
                img[200:220, 40:400] = (229, 243, 255)
            else:
                img[150:166, 300:302] = 0
        return at, img
    img0 = plain()[1]
    assert img0[210, 100].tolist() == [235, 235, 235]
    monkeypatch.setattr(bp, "_grab", lambda w: picture())
    got = ask("save")
    marks.append("cursor")
    assert got.confirm().ok and program.hits == ["Save"]
    got = ask("save")
    marks.append("row")
    assert not got.confirm().ok and program.hits == ["Save"]


@pytest.mark.parametrize("extra", ["Enter your password", "Card number", "OTP sent", "Enter PIN", "Enter the 6 digit code", "Sign in"])
def test_never_where_secrets_or_cards_are_asked(program, extra):
    program.extra = extra
    got = ask("save")
    assert got.confirm is None and not got.ok


def test_never_for_paying_never_in_a_browser_and_not_without_a_reader(program, monkeypatch):
    assert ask("pay now").confirm is None
    monkeypatch.setattr(ui, "process_name", lambda w: "chrome")
    assert ask("save").confirm is None
    monkeypatch.setattr(ui, "process_name", lambda w: "oldward")
    monkeypatch.setattr(bp, "read_all", lambda img: [])
    got = ask("save")
    assert got.confirm is None and "can't read pictures" in got.text


def test_a_crash_of_the_reader_is_not_a_crash_of_jarvis(monkeypatch):
    img = np.zeros((60, 80, 3), np.uint8)
    for program, want in (("import os; os._exit(3)", []), ("import time; time.sleep(60)", []), ("print('nonsense')", []),
                          ("import sys\nwhile sys.stdin.buffer.readline():\n sys.stdin.buffer.read(60*80*3); print('[[[\"Save\", 1, 2, 3, 4]]]', flush=True)", [[("Save", 1, 2, 3, 4)]])):
        h = bp._Helper()
        monkeypatch.setattr(h, "_start", lambda program=program, h=h: setattr(h, "_p", subprocess.Popen([sys.executable, "-c", program], stdin=subprocess.PIPE, stdout=subprocess.PIPE)))
        assert h.read(img, wait=1.5) == want
        if want:
            h._p.kill()
            h._p.wait()
            assert h.read(img, wait=5) == want  # started again by itself
        h._p.kill()


def test_a_button_windows_knows_is_still_pressed_the_ordinary_way(program, monkeypatch):
    monkeypatch.setattr(bp, "aim", lambda *a: pytest.fail("tier 2 must not be used"))
    monkeypatch.setattr(ui, "aim", lambda app, name, types: (SimpleNamespace(name="Save", window=program.window), ""))
    assert "doesn't tell me" not in ask("save").text


@pytest.mark.parametrize("problem", ["There are 2 called 'save', so I can't tell which one.", ui._REFUSED, "Old Ward Program isn't open. Say 'open Old Ward Program' first."])
def test_other_refusals_are_final(program, monkeypatch, problem):
    monkeypatch.setattr(ui, "aim", lambda app, name, types: (None, problem))
    got = ask("save")
    assert got.confirm is None and got.text == problem
