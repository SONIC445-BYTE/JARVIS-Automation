"""One click shows which button is meant. Fake screen; the real one is in tools/live_check.py."""
import pytest

from AgentCore import about_you, jobs
from AgentCore.skills import any_app as skill
from AgentCore.skills.base import SkillRegistry
from platform_adapters import any_app as ui
from platform_adapters import show_me
from tests.test_any_app import El, Win, _process, desk  # noqa: F401  (_process is a fixture)


class Eyes:
    """Tier 2 finds nothing here."""
    def aim(self, app, name): return None, f"I can't find '{name}' there."


class Shown:
    def __init__(self, *answers): self.answers, self.asked = list(answers), 0

    program = staticmethod(show_me.program)

    def watch(self, window, app):
        self.asked += 1
        return self.answers.pop(0)


@pytest.fixture
def ward(monkeypatch):
    w = Win("Ward App", [], proc="wardapp")
    w.pressed = []
    w.kids = [El("Button", "Rpt", on=lambda: (w.pressed.append("rpt"), w.kids.append(El("Text", "Report"))))]
    monkeypatch.setattr(ui, "_desktop", lambda d=None: desk(w))
    monkeypatch.setattr("platform_adapters.verify._uia_desktop", lambda: desk(w))
    return w


def _reg(shown):
    return SkillRegistry(skill.make_skills(picture=Eyes(), shown=shown))


def test_shown_once_and_found_by_name_from_then_on(ward):
    reg = _reg(Shown(("Rpt", "")))
    r = reg.run("press reports in ward app")
    assert not ward.pressed and r.text == "I can't find 'reports' there. You can show me: say yes, and then click on it once in ward app. That one click only shows it to me, it presses nothing."
    r = r.confirm()
    assert r.text == "That is 'Rpt'. Shall I press it when you say 'reports' in ward app? I'll keep both names on this PC, so there should be nothing about a patient in them. Say yes or no." and about_you.AboutYou().all() == {}
    assert r.confirm().text == "Okay. In ward app, 'reports' is 'Rpt' from now on. Say it again, and I'll press it."
    r = reg.run("press the reports in ward app")
    assert r.text == "Press 'Rpt' in ward app? Say yes or no." and not ward.pressed  # it still asks, with the real name
    assert r.confirm().ok and ward.pressed == ["rpt"]


def test_without_a_yes_nothing_is_watched_or_kept(ward):
    shown = Shown(("Rpt", ""))
    reg = _reg(shown)
    reg.run("press reports in ward app")
    assert shown.asked == 0
    reg.run("press reports in ward app").confirm()  # watched, but not kept
    assert about_you.AboutYou().all() == {} and shown.asked == 1


def test_a_click_that_tells_nothing_keeps_nothing(ward):
    r = _reg(Shown(("", "That click wasn't in ward app."))).run("press reports in ward app").confirm()
    assert r.text == "That click wasn't in ward app. I haven't kept anything." and not r.ok and r.confirm is None


def test_it_belongs_to_one_program(ward):
    about_you.keep_button("otherapp", "reports", "Rpt")
    assert "You can show me" in _reg(Shown()).run("press reports in ward app").text


def test_a_button_that_is_gone_can_be_shown_again(ward):
    about_you.keep_button("wardapp", "reports", "Old name")
    assert "You can show me" in _reg(Shown()).run("press reports in ward app").text


@pytest.mark.parametrize("said", ["press pay in ward app", "press sign in in ward app"])
def test_never_offered_for_what_a_person_must_do(ward, said):
    r = _reg(Shown()).run(said)
    assert r.confirm is None and "show me" not in r.text


@pytest.mark.parametrize("why", [ui._REFUSED, "I can't see ward app on the screen.", "I see 'reports' in 2 places, so I can't tell which one.",
                                 "ward app doesn't tell me what its buttons are called, and I can't read pictures of the screen on this PC."])
def test_offered_only_when_both_looks_simply_found_nothing(ward, why):
    class Refuses:
        def aim(self, app, name): return None, why
    r = SkillRegistry(skill.make_skills(picture=Refuses(), shown=Shown())).run("press reports in ward app")
    assert r.text == why and r.confirm is None and not r.ok


def test_never_offered_in_a_browser(ward):
    ward.proc = "chrome"
    r = _reg(Shown()).run("press reports in chrome")
    assert r.confirm is None and "show me" not in r.text


def test_in_a_chain_of_orders_being_shown_is_not_the_step_being_done(ward):
    from tests.test_agent_supervised import _talk
    from unittest import mock
    with mock.patch.object(show_me, "watch", side_effect=AssertionError("not here")), \
            mock.patch("platform_adapters.by_picture.aim", lambda app, name: (None, f"I can't find '{name}' there.")):
        _, _, spoken = _talk("press reports in ward app and then press rpt in ward app", "yes", "yes", "yes", "yes")
    said = " ".join(spoken)
    assert "I can't find 'reports' there" in said and "You can show me" not in said and "All " not in said and not ward.pressed, spoken


def test_forgotten_in_every_program():
    from tests.test_agent_supervised import _talk
    about_you.keep_button("one", "reports", "A")
    about_you.keep_button("two", "reports", "B")
    _talk("forget the button reports")
    assert about_you.AboutYou().all() == {}


def test_shown_and_forgotten_with_the_rest():
    from tests.test_agent_supervised import _talk
    about_you.keep_button("wardapp", "reports", "Rpt")
    _, _, spoken = _talk("what do you remember about me", "forget the button reports", "what do you remember about me")
    assert "in wardapp, 'reports' is the button 'Rpt'" in spoken[0] and spoken[1] == "Okay, I've forgotten it." and spoken[2].startswith("I don't remember anything")


def test_two_questions_after_each_other_in_the_talk(ward, monkeypatch):
    from AgentCore import skills
    from tests.test_agent_supervised import _talk
    monkeypatch.setattr(show_me, "watch", lambda window, app: ("Rpt", ""))
    monkeypatch.setattr("platform_adapters.by_picture.aim", lambda app, name: (None, f"I can't find '{name}' there."))
    _, _, spoken = _talk("press reports in ward app", "yes", "yes", "press reports in ward app", "yes")
    assert spoken[1].startswith("That is 'Rpt'.") and spoken[2].startswith("Okay. In ward app") and ward.pressed == ["rpt"], spoken
    assert skills


# -- the click itself ------------------------------------------------------------

def _click(inside=True): return lambda mine, seconds, framed: (inside, (5, 5))


@pytest.mark.parametrize("hit,name,wrong", [
    (("Button", "Rpt"), "Rpt", ""), (("MenuItem", " Reports "), "Reports", ""), (("MenuItem", "Reports\tCtrl+R"), "Reports", ""), (("MenuItem", "OK\tPay now"), "", "for you to do"), (("Button", "Stop\tall infusions"), "Stop\tall infusions", ""),
    (("ListItem", "Ramesh Kumar bed 7"), "", "can hold a patient's name"), (("TreeItem", "Asha"), "", "can hold a patient's name"),
    (("Hyperlink", "Asha Das"), "", "can hold a patient's name"), (("TabItem", "Asha Das 45 F"), "", "can hold a patient's name"), (("Edit", "Name"), "", "isn't a button"), (("", ""), "", "isn't a button"), (None, "", "couldn't see"),
    (("Button", ""), "", "doesn't tell me a name"), (("Button", "x" * 41), "", "doesn't tell me a name"), (("Button", "Pay now"), "", "for you to do"),
])
def test_what_is_taken_from_a_click(hit, name, wrong):
    got = show_me.watch(Win("Ward App", []), "ward app", _click(), lambda p: hit, seconds=1)
    assert got[0] == name and wrong in got[1] and (name or got[1])


def test_a_browsers_tab_can_hold_a_name():
    assert show_me.watch(Win("x - Google Chrome", [], proc="chrome"), "chrome", _click(), lambda p: ("TabItem", "Asha Das - report"), seconds=1)[0] == ""


def test_a_click_elsewhere_or_none_at_all():
    never = lambda p: pytest.fail("nothing to look at")  # noqa: E731
    assert show_me.watch(Win("Ward App", []), "ward app", _click(False), never) == ("", "That click wasn't in ward app.")
    assert show_me.watch(Win("Ward App", []), "ward app", lambda mine, seconds, framed: None, never) == ("", "I didn't see a click in ward app.")


def test_no_windows_no_watching():
    import sys
    if sys.platform != "win32":
        assert "can't watch" in show_me.watch(Win("Ward App", []), "ward app")[1]


def test_calculator_and_settings_share_one_program_but_not_their_buttons():
    frame = Win("Calculator", [], proc="applicationframehost")
    assert show_me.program(frame, "the Calculator") != show_me.program(frame, "Settings") and show_me.program(Win("x", [], proc="winword"), "word") == "winword"


@pytest.mark.parametrize("said", ["ok", "now", "please"])
def test_a_word_that_is_no_name_is_not_learned(ward, said):
    assert "show me" not in _reg(Shown()).run(f"press {said} in ward app").text
    assert not about_you.keep_button("wardapp", said, "Rpt") and about_you.button("wardapp", said) == ""


# -- the hook, against a made-up user32 ----------------------------------------------

DOWN, UP, RIGHT_DOWN, RIGHT_UP = 0x201, 0x202, 0x204, 0x205
WARD, MENU, DIALOG, OTHER, FRAME, INNER = 11, 12, 13, 14, 15, 16


class User32:
    """Windows' part: `script` is [(seconds after the start, what, window it lands on)]."""
    owners = {WARD: 1, MENU: 1, DIALOG: 1, OTHER: 2, FRAME: 3, INNER: 4}
    roots = {}

    def __init__(self, script, swapped=0):
        self.script, self.swapped = list(script), swapped
        self.passed, self.hook, self.removed, self.began, self.under = [], None, 0, None, 0
        for name in ("SetWindowsHookExW", "CallNextHookEx", "UnhookWindowsHookEx", "WindowFromPoint", "GetAncestor", "GetWindowThreadProcessId", "EnumChildWindows"):
            setattr(self, name, type("F", (), {"__call__": staticmethod(getattr(self, "_" + name))})())

    def GetSystemMetrics(self, n): return self.swapped
    def GetDoubleClickTime(self): return 200
    def TranslateMessage(self, m): pass
    def DispatchMessageW(self, m): pass
    def _SetWindowsHookExW(self, kind, call, module, thread):
        import time
        self.hook, self.began = call, time.monotonic()
        return 77
    def _UnhookWindowsHookEx(self, hook): self.removed += 1
    def _CallNextHookEx(self, hook, code, what, where): return 0
    def _WindowFromPoint(self, pt): return self.under
    def _GetAncestor(self, hwnd, how): return self.roots.get(hwnd, hwnd)
    def _GetWindowThreadProcessId(self, hwnd, out): out._obj.value = self.owners.get(hwnd, 0)
    def _EnumChildWindows(self, parent, call, extra): call(INNER, 0)

    def PeekMessageW(self, msg, window, low, high, remove):
        import ctypes
        import time
        while self.script and time.monotonic() - self.began >= self.script[0][0]:
            _, what, self.under = self.script.pop(0)
            place = (ctypes.c_long * 8)(5, 6)
            if not self.hook(0, what, ctypes.addressof(place)):
                self.passed.append(what)
        return 0


def _hook(monkeypatch, script, mine=WARD, framed=False, seconds=0.5, swapped=0):
    import ctypes
    user = User32(script, swapped)
    monkeypatch.setattr(ctypes, "WinDLL", lambda *a, **k: user, raising=False)
    monkeypatch.setattr(ctypes, "WINFUNCTYPE", ctypes.CFUNCTYPE, raising=False)
    got = show_me._one_click(mine, seconds, framed)
    left = [what for _, what, _ in user.script]  # what comes after the hook is gone reaches the program
    assert user.removed == 1
    return got, user.passed + left


@pytest.mark.parametrize("where,inside", [(WARD, True), (MENU, True), (DIALOG, True), (OTHER, False)])
def test_the_click_reaches_no_program_wherever_it_lands(monkeypatch, where, inside):
    assert _hook(monkeypatch, [(0.05, DOWN, where), (0.1, UP, where)]) == ((inside, (5, 6)), [])


def test_neither_does_the_rest_of_a_double_click(monkeypatch):
    assert _hook(monkeypatch, [(0.05, DOWN, WARD), (0.06, UP, WARD), (0.15, DOWN, WARD), (0.16, UP, WARD)])[1] == []
    assert _hook(monkeypatch, [(0.05, DOWN, WARD), (0.06, UP, WARD), (0.6, DOWN, WARD), (0.61, UP, WARD)])[1] == [DOWN, UP]  # a click of its own, whole


def test_press_and_letting_go_stay_together(monkeypatch):
    assert _hook(monkeypatch, [(0.45, DOWN, WARD), (1.2, UP, WARD)]) == ((True, (5, 6)), [])  # held beyond the time to watch
    assert _hook(monkeypatch, [(0.02, UP, WARD), (0.05, DOWN, WARD), (0.1, UP, OTHER)])[1] == [UP]  # pressed before JARVIS looked


def test_nobody_clicks_and_the_right_button_is_left_alone(monkeypatch):
    assert _hook(monkeypatch, [], seconds=0.1) == (None, [])
    assert _hook(monkeypatch, [(0.02, RIGHT_DOWN, WARD), (0.04, RIGHT_UP, WARD)], seconds=0.1) == (None, [RIGHT_DOWN, RIGHT_UP])
    assert _hook(monkeypatch, [(0.02, RIGHT_DOWN, WARD), (0.04, RIGHT_UP, WARD)], swapped=1) == ((True, (5, 6)), [])


def test_calculator_is_not_settings(monkeypatch):
    assert _hook(monkeypatch, [(0.05, DOWN, INNER), (0.06, UP, INNER)], mine=FRAME, framed=True)[0][0] is True
    monkeypatch.setitem(User32.owners, OTHER, 3)  # another app in the same kind of frame
    assert _hook(monkeypatch, [(0.05, DOWN, OTHER), (0.06, UP, OTHER)], mine=FRAME, framed=True)[0][0] is False
