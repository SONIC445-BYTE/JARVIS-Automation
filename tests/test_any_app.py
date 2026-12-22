"""Working inside any app: exact names, asks first, checks after."""
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore.skills import any_app as skill
from AgentCore.skills.base import SkillRegistry
from platform_adapters import any_app as ui


class El:
    def __init__(self, kind, name, on=None, value=None, password=False):
        self.element_info = SimpleNamespace(control_type=kind, name=name,
                                            element=SimpleNamespace(CurrentIsPassword=password))
        self._n = name
        if on is not None:
            self.iface_invoke = SimpleNamespace(Invoke=on)
        if value is not None:
            v = SimpleNamespace(CurrentValue=value)
            v.SetValue = lambda t: setattr(v, "CurrentValue", t)
            self.iface_value = v

    def window_text(self): return self._n
    def is_visible(self): return True
    def is_enabled(self): return True


class Win(El):
    def __init__(self, title, kids):
        super().__init__("Window", title)
        self.kids = kids

    def descendants(self): return list(self.kids)


def desk(*wins): return SimpleNamespace(windows=lambda: list(wins))


def app(**kw):
    w = Win("Ward App", [])
    w.pressed = []
    w.kids = [El("Button", "&Save...", on=lambda: (w.pressed.append("save"), w.kids.append(El("Text", "Saved")))),
              El("Button", "Dead", on=lambda: w.pressed.append("dead")),
              El("Button", "Next"), El("Button", "Next"),
              El("Button", "Pay now", on=lambda: w.pressed.append("pay")),
              El("ListItem", "Ramesh Kumar bed 7"), El("Button", "Close"),
              El("Edit", "Ward", value=""), El("Edit", "Notes", value="old text"),
              El("Edit", "Code", value="", password=True)]
    return w


def test_press_exact_name_and_sees_the_change():
    w = app()
    out = ui.press("ward app", "save button", desk(w), wait=0)
    assert (out.ok, out.verified, w.pressed) == (True, True, ["save"])


def test_no_change_is_never_called_done():
    out = ui.press("ward app", "dead", desk(app()), wait=0)
    assert out.verified is None and "couldn't see anything change" in out.text


@pytest.mark.parametrize("name", ["sav", "next", "pay now", "missing"])
def test_partial_ambiguous_money_or_missing_touches_nothing(name):
    w = app()
    assert ui.press("ward app", name, desk(w), wait=0).ok is False
    assert w.pressed == []


def test_two_windows_or_none_stop():
    assert "2 windows" in ui.find_window("ward app", desk(app(), app()))[1]
    assert "isn't open" in ui.find_window("ward app", desk())[1]
    assert ui.find_window("war", desk(app()))[0] is None


def test_typing_reads_back_and_never_overwrites_or_fills_passwords():
    w = app()
    assert ui.type_into("ward app", "ward", "Skin", desk(w)).verified is True
    assert ui.type_into("ward app", "notes", "x", desk(w)).code == "not_empty"
    assert ui.type_into("ward app", "code", "1234", desk(w)).ok is False
    assert [k.iface_value.CurrentValue for k in w.kids if k.element_info.control_type == "Edit"] == ["Skin", "old text", ""]


def test_spoken_list_leaves_out_rows_that_may_be_patients():
    names = ui.list_names(app())
    assert "&Save..." in names and not any("Ramesh" in n for n in names) and "Close" not in names


def _run(text, w):
    with mock.patch("platform_adapters.verify._uia_desktop", return_value=desk(w)), \
            mock.patch.object(skill, "audit_skill", return_value="") as audit:
        r = SkillRegistry(skill.make_skills()).run(text)
        return r, (r.confirm() if r.confirm else None), audit


def test_voice_asks_first():
    w = app()
    with mock.patch("platform_adapters.verify._uia_desktop", return_value=desk(w)):
        r = SkillRegistry(skill.make_skills()).run("press save in ward app")
    assert r.confirm is not None and "Say yes or no" in r.text and w.pressed == []


def test_voice_after_yes_acts_and_audits():
    w = app()
    r, done, audit = _run("click save in ward app", w)
    assert done.ok and w.pressed == ["save"]
    assert audit.call_args.args[2] == "app:ward app"


def _loop(words, w):
    from tests_chat_helper import chat_service
    from AgentCore.skills.base import SkillRegistry as R
    s = chat_service("")
    heard = list(words)
    s._stt = SimpleNamespace(listen_once=lambda timeout=8.0: heard.pop(0) if heard else None)
    s.COMMAND_TIMEOUT = 0.3
    s._router.skills = R(skill.make_skills())
    s._router.classify.return_value = SimpleNamespace(
        handler="skill", intent_type=SimpleNamespace(value="command"), extracted_entities={"skill": "app_press"})
    with mock.patch("platform_adapters.verify._uia_desktop", return_value=desk(w)), \
            mock.patch.object(skill, "audit_skill", return_value=""):
        s._conversation_loop(single_command=True)
    return [c.args[0] for c in s._speak.call_args_list], s


@pytest.mark.parametrize("answer,pressed", [("yes", ["save"]), ("no", []), ("open calculator", []), (None, [])])
def test_in_the_loop_only_a_yes_presses(answer, pressed):
    w = app()
    said, s = _loop(["press save in ward app"] + ([answer] if answer else []), w)
    assert w.pressed == pressed
    assert getattr(s, "_pending_skill", None) is None


START = [{"Name": "VLC media player", "AppID": "vlc"}, {"Name": "Word", "AppID": "word"}, {"Name": "WordPad", "AppID": "wp"},
         {"Name": "Uninstall VLC", "AppID": "bad"}, {"Name": "Ward Pro 1", "AppID": "w1"}, {"Name": "Ward Pro 2", "AppID": "w2"}]


@pytest.mark.parametrize("said,app_id", [("open vlc", "vlc"), ("please open the microsoft word app", "word"),
                                         ("launch wordpad", "wp")])
def test_opens_any_start_menu_app_and_sees_its_window(said, app_id):
    wins, started = [], []

    def launch(i):
        started.append(i)
        wins.append(Win("New window", []))
    out = ui.open_from_words(said, apps=START, desktop=SimpleNamespace(windows=lambda: list(wins)), launch=launch, wait=0)
    assert started == [app_id] and out.verified is True


@pytest.mark.parametrize("said", ["open ward pro", "open c:\\\\evil.exe", "open https://evil.example", "open powershell -c x",
                                  "open wor"])
def test_never_guesses_or_runs_a_path(said):
    started = []
    out = ui.open_from_words(said, apps=START, desktop=desk(), launch=started.append, wait=0)
    assert out.ok is False and started == []


def test_other_words_are_not_open_requests():
    assert ui.open_from_words("tell me about vlc", apps=START) is None


def test_no_window_is_not_called_open():
    out = ui.open_from_words("open vlc", apps=START, desktop=desk(), launch=lambda i: None, wait=0)
    assert out.verified is None and "didn't see a new window" in out.text
