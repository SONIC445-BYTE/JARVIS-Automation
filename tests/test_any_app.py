"""Working inside any app: exact names, asks first, checks after."""
from itertools import chain, repeat
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore.skills import any_app as skill
from AgentCore.skills.base import SkillRegistry
from platform_adapters import any_app as ui


class El:
    def __init__(self, kind, name, on=None, value=None, password=False, handle=None, cls=""):
        self.element_info = SimpleNamespace(control_type=kind, name=name, handle=handle, process_id=0, class_name=cls,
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
    n = 100

    def __init__(self, title, kids, proc=""):
        Win.n += 1
        super().__init__("Window", title, handle=Win.n)
        self.kids, self.proc = kids, proc

    def descendants(self): return list(self.kids)


@pytest.fixture(autouse=True)
def _process():
    with mock.patch.object(ui, "process_name", side_effect=lambda w: getattr(w, "proc", "")):
        yield


def desk(*wins): return SimpleNamespace(windows=lambda: list(wins))


def press(app_name, name, d, wait=0):
    t, problem = ui.aim(app_name, name, ui.PRESSABLE, d)
    return ui.press(t, d, wait) if t else ui.Outcome(False, False, problem, "no_target")


def type_into(app_name, field, words, d):
    t, problem = ui.aim(app_name, field, ui.TYPEABLE, d)
    return ui.type_into(t, words, d) if t else ui.Outcome(False, False, problem, "no_target")


def app(**kw):
    w = Win("Ward App", [])
    w.pressed = []
    w.kids = [El("Button", "&Save...", on=lambda: (w.pressed.append("save"), w.kids.append(El("Text", "Saved")))),
              El("Button", "Dead", on=lambda: w.pressed.append("dead")),
              El("Button", "Next"), El("Button", "Next"),
              El("Button", "Pay now", on=lambda: w.pressed.append("pay")),
              El("ListItem", "Ramesh Kumar bed 7"), El("Button", "Close"),
              El("Edit", "Ward", value=""), El("Edit", "Notes", value="old text"),
              El("Edit", "Bed", value="")]
    return w


def test_press_exact_name_and_sees_the_change():
    w = app()
    out = press("ward app", "save button", desk(w))
    assert (out.ok, out.verified, w.pressed) == (True, True, ["save"])


def test_no_change_is_never_called_done():
    out = press("ward app", "dead", desk(app()))
    assert out.verified is None and "couldn't see anything change" in out.text


@pytest.mark.parametrize("name", ["sav", "next", "pay now", "missing"])
def test_partial_ambiguous_money_or_missing_touches_nothing(name):
    w = app()
    assert press("ward app", name, desk(w)).ok is False
    assert w.pressed == []


def test_two_windows_or_none_stop():
    assert "2 windows" in ui.find_window("ward app", desk(app(), app()))[1]
    assert "isn't open" in ui.find_window("ward app", desk())[1]
    assert ui.find_window("war", desk(app()))[0] is None


def test_typing_reads_back_and_never_overwrites_or_fills_passwords():
    w = app()
    assert type_into("ward app", "ward", "Skin", desk(w)).verified is True
    assert type_into("ward app", "notes", "x", desk(w)).code == "not_empty"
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
    assert audit.call_args.args[2] == "app:unknown"  # the program, never the spoken name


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


@pytest.mark.parametrize("answer,pressed", [("yes", ["save"]), ("no", []), ("please don't", []), ("yes, no wait", []), ("open calculator", []), (None, [])])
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


# ---- every example from the independent review of 9d12f136

@pytest.mark.parametrize("reply", ["please don't", "please no", "sure no", "yes, no wait", "yes but not that one",
                                   "do it later", "no", "maybe", "", "please", "don't do it", "not yes"])
def test_unclear_replies_are_not_a_yes(reply):
    import jarvis
    assert jarvis._is_affirmative(reply) is False


@pytest.mark.parametrize("reply", ["yes", "Yes.", "yes please", "go ahead", "yes, go ahead", "Jarvis, yes", "sure", "do it"])
def test_plain_yes_is_a_yes(reply):
    import jarvis
    assert jarvis._is_affirmative(reply) is True


def test_the_window_asked_about_is_the_only_one_touched():
    hit = []
    a = Win("Letter A - Editor", [El("Button", "Delete", on=lambda: hit.append("A"))])
    b = Win("Patient B - Editor", [El("Button", "Delete", on=lambda: hit.append("B"))])
    t, _ = ui.aim("editor", "delete", ui.PRESSABLE, desk(a))
    assert ui.press(t, desk(b), 0).code == "target_changed" and hit == []
    a._n = "Patient C - Editor"  # same window, other document
    assert ui.press(t, desk(a), 0).code == "target_changed" and hit == []


def test_a_web_page_about_an_app_is_not_the_app():
    page = Win("Notepad tips - Google Chrome", [], proc="chrome")
    assert ui.find_window("notepad", desk(page))[0] is None
    assert ui.find_window("chrome", desk(page))[0] is page
    assert ui.find_window("word", desk(Win("Letter - Word", [], proc="winword")))[0] is not None


@pytest.mark.parametrize("label", ["Payment", "Make payment", "Confirm order", "Place your order", "PayPal", "Subscribe",
                                   "Withdraw", "Approve", "Sign-in", "Log-in", "Log on", "Continue with Google",
                                   "Card number", "CVV", "Security code", "One-time code", "I'm human"])
def test_money_sign_in_and_human_checks_are_refused(label):
    w = Win("Shop", [El("Button", label, on=lambda: 1 / 0), El("Edit", label, value="")])
    for types in (ui.PRESSABLE, ui.TYPEABLE):
        assert ui.aim("shop", label, types, desk(w))[0] is None


def test_sign_in_and_payment_windows_are_refused_whole():
    for title in ("Checkout - Shop", "Sign in to your account - Shop"):
        w = Win(title, [El("Button", "Proceed", on=lambda: 1 / 0)])
        assert ui.aim("shop", "proceed", ui.PRESSABLE, desk(w))[0] is None
    w = Win("Shop", [El("Button", "Proceed", on=lambda: 1 / 0), El("Edit", "x", value="", password=True)])
    assert ui.aim("shop", "proceed", ui.PRESSABLE, desk(w))[0] is None


def test_a_box_windows_cannot_describe_is_treated_as_a_password():
    box = El("Edit", "Code", value="")
    box.element_info.element = None
    assert ui.aim("shop", "code", ui.TYPEABLE, desk(Win("Shop", [box])))[0] is None


def test_dictated_words_are_typed_exactly():
    w = app()
    said = "give two tablets at seven thirty p m, no one to skip"
    with mock.patch("platform_adapters.verify._uia_desktop", return_value=desk(w)), \
            mock.patch.object(skill, "audit_skill", return_value=""):
        from AgentCore.skills import NormalizingRegistry
        r = NormalizingRegistry(skill.make_skills()).run(f"type {said} into the ward box in ward app")
        assert said in r.text
        r.confirm()
    assert w.kids[7].iface_value.CurrentValue == said


def test_spoken_number_finds_a_digit_button():
    from AgentCore.skills import NormalizingRegistry
    w = Win("Calc", [El("Button", "7", on=lambda: None)])
    with mock.patch("platform_adapters.verify._uia_desktop", return_value=desk(w)):
        assert "Press '7'" in NormalizingRegistry(skill.make_skills()).run("press seven in calc").text


def test_a_screen_that_changes_by_itself_proves_nothing():
    w = Win("Clock", [El("Button", "Dead", on=lambda: None)])
    ticks = iter(range(1000))
    w.descendants = lambda: w.kids + [El("Text", str(next(ticks)))]
    out = press("clock", "dead", desk(w))
    assert out.verified is None and "changes by itself" in out.text


def test_another_window_changing_its_title_is_not_an_app_opening():
    other = Win("Doc", [])
    out = ui.open_from_words("open vlc", apps=START, desktop=desk(other),
                             launch=lambda i: setattr(other, "_n", "*Doc"), wait=0)
    assert out.verified is None


def test_browser_tabs_are_not_read_out():
    w = Win("x - Google Chrome", [El("TabItem", "Ramesh Kumar HIV report"), El("Button", "Reload")], proc="chrome")
    assert ui.list_names(w) == ["Reload"]


def test_no_mouse_click_when_there_is_no_action():
    b = El("Button", "Odd")
    b.click_input = lambda: 1 / 0
    assert press("shop", "odd", desk(Win("Shop", [b]))).code == "no_action"


def test_same_named_apps_and_command_windows_are_not_opened():
    started = []
    twins = [{"Name": "Ward", "AppID": "a"}, {"Name": "Ward", "AppID": "b"}, {"Name": "Windows PowerShell", "AppID": "ps"}]
    for said in ("open ward", "open windows powershell", "open powershell"):
        assert ui.open_from_words(said, apps=twins, desktop=desk(), launch=started.append, wait=0).ok is False
    assert started == []


@pytest.mark.parametrize("said", ["what can you do in an emergency", "choose the best drug in pneumonia",
                                  "type patient is in the icu box in notepad"])
def test_other_sentences_are_left_alone(said):
    assert SkillRegistry(skill.make_skills()).find(said) is None


@pytest.mark.parametrize("said,adapter,action", [("open new tab", "browser", "new_tab"), ("new tab", "browser", "new_tab"),
                                                 ("close tab", "browser", "close_tab"),
                                                 ("go to example.com", "browser", "send_message")])
def test_tab_and_site_commands_reach_the_browser_connector(said, adapter, action):
    from AgentCore.intent_router import IntentRouter
    i = IntentRouter().classify(said)
    # Chrome isn't on every test PC: then the gate names it as not installed.
    assert "chrome" in i.original_text and i.handler in ("action", "action_not_installed")
    if i.handler == "action":
        x = i.extracted_entities["resolved_intent"]
        assert (x.adapter, x.action) == (adapter, action)


def test_close_tab_never_presses_keys_in_another_window():
    from platform_adapters.browser_adapter import BrowserAdapter
    b = BrowserAdapter.__new__(BrowserAdapter)
    b.dry_run, b.backend = False, mock.Mock()
    b.log_action = mock.Mock()
    b.backend.activate_window.return_value = False
    assert b.close_tab() is False
    b.backend.activate_window.return_value = True  # "chrome shortcuts.docx - Word"
    b.open_app = lambda: True
    with mock.patch("platform_adapters.verify.front_process", return_value="winword"), mock.patch("time.sleep"):
        assert b.close_tab() is False and b.new_tab() is False
    b.backend.hotkey.assert_not_called()
    with mock.patch("platform_adapters.verify.front_process", return_value="chrome"), mock.patch("time.sleep"):
        b.close_tab()
    b.backend.hotkey.assert_called_once_with("ctrl", "w")


@pytest.mark.parametrize("after,ok", [(["Untitled - Notepad"], False), ([], True)])
def test_closing_is_checked(after, ok):
    from platform_adapters.text_editor_adapter import TextEditorAdapter
    t = TextEditorAdapter.__new__(TextEditorAdapter)
    t.dry_run, t.backend, t.log_action = False, mock.Mock(), mock.Mock()
    t.backend.close_window.return_value = True
    seen = iter([["Untitled - Notepad"]])
    with mock.patch("platform_adapters.verify.window_titles", side_effect=lambda: next(seen, after)), \
            mock.patch("time.sleep"), mock.patch("time.time", side_effect=iter(range(0, 1000, 3)).__next__):
        assert t.close_app() is ok
    assert ("still open" in t.last_report) is (not ok)


def test_edges_hidden_character_does_not_matter():
    w = Win("Example - Profile 1 - Microsoft\u200b Edge", [], proc="msedge")
    for said in ("edge", "microsoft edge", "microsoft\u200b edge"):
        assert ui.find_window(said, desk(w))[0] is w


@pytest.mark.parametrize("title,loaded", [("amazon.com/s?k=stethoscope", False), ("amazon.com", False),
                                          ("Amazon.com. Spend less. Smile more.", True)])
def test_a_bare_address_is_not_a_loaded_page(title, loaded):
    from platform_adapters import verify
    with mock.patch.object(verify, "active_title", return_value=title + " - Google Chrome"):
        assert bool(verify.wait_for_active_page("amazon", timeout=0, browser_only=True)) is loaded


def test_a_switch_during_the_last_screen_reads_is_caught():
    # Review M1: the title changes while press() is reading the screen.
    hit = []
    w = Win("Letter A - Editor", [El("Button", "Delete", on=lambda: hit.append(1))])
    t, _ = ui.aim("editor", "delete", ui.PRESSABLE, desk(w))
    real, n = ui.snapshot, []

    def reading(win):
        n.append(1)
        out = real(win)
        if len(n) == 2:
            w._n = "Patient B - Editor"
        return out
    with mock.patch.object(ui, "snapshot", side_effect=reading):
        assert ui.press(t, desk(w), 0).code == "target_changed"
    assert hit == []


def test_same_title_other_patient_is_caught():
    hit = []
    w = Win("Hospital EMR", [El("Button", "Delete", on=lambda: hit.append(1)), El("Text", "Asha"), El("Edit", "Note", value="")])
    d = desk(w)
    t, _ = ui.aim("hospital emr", "delete", ui.PRESSABLE, d)
    box, _ = ui.aim("hospital emr", "note", ui.TYPEABLE, d)
    w.kids[1]._n = "Ramesh"
    assert ui.press(t, d, 0).code == "target_changed" and hit == []
    assert ui.type_into(box, "x", d).code == "target_changed"


@pytest.mark.parametrize("label", ["PayNow", "Recharge", "Top up", "Place bid", "Book now", "Proceed to pay", "Redeem", "Send \u20b9500", "Add to cart"])
def test_more_money_buttons_are_refused(label):
    assert ui.aim("shop", label, ui.PRESSABLE, desk(Win("Shop", [El("Button", label, on=lambda: 1 / 0)])))[0] is None


def test_a_page_titled_like_an_app_is_still_a_page():
    assert ui.find_window("notepad", desk(Win("Notepad", [], proc="chrome")))[0] is None
    assert ui.find_window("microsoft word", desk(Win("Letter - Word", [], proc="winword")))[0] is not None


@pytest.mark.parametrize("document,prompt", [(None, False), ("text", True)])
def test_nothing_is_typed_into_a_notepad_it_cannot_read_or_that_asks_to_save(document, prompt):
    from platform_adapters import text_editor_adapter as mod
    t = mod.TextEditorAdapter.__new__(mod.TextEditorAdapter)
    t.dry_run, t.backend, t.log_action, t.open_app = False, mock.Mock(), mock.Mock(), lambda: True
    w = Win("*note - Notepad", [El("Button", "Don't Save")] if prompt else [])
    with mock.patch.object(mod.sys, "platform", "win32"), mock.patch("time.sleep"), \
            mock.patch("platform_adapters.verify.wait_for_title", return_value="x"), \
            mock.patch("platform_adapters.verify.document_text", return_value=document), \
            mock.patch("platform_adapters.verify._uia_desktop", return_value=desk(w)):
        assert t.send_message("", "shopping list") is False
    t.backend.type_text.assert_not_called()
    t.backend.press.assert_not_called()


@pytest.mark.parametrize("title", ["Booking.com", "Node.js"])
def test_real_titles_with_a_dot_count_as_loaded(title):
    from platform_adapters import verify
    with mock.patch.object(verify, "active_title", return_value=title + " - Google Chrome"):
        assert verify.wait_for_active_page(".", timeout=0, browser_only=True) == title


def _notepad(window):
    from platform_adapters.text_editor_adapter import TextEditorAdapter
    t = TextEditorAdapter.__new__(TextEditorAdapter)
    t.dry_run, t.backend, t.log_action = False, mock.Mock(), mock.Mock()
    t.backend.close_window.return_value = True
    return t


def test_a_dismissed_save_prompt_is_not_a_closed_app():
    # Live run 51054317601: only the prompt (titled "Notepad") went away.
    t = _notepad(None)
    seen = iter([["*note - Notepad", "Notepad"]])
    with mock.patch("platform_adapters.verify.window_titles", side_effect=lambda: next(seen, ["*note - Notepad"])), \
            mock.patch("time.sleep"), mock.patch("time.time", side_effect=iter(range(0, 1000, 3)).__next__):
        assert t.close_app() is False


PROMPTS = {
    "two windows": lambda: [Win("a - Notepad", []), Win("*b - Notepad", [El("Button", "Don't Save")])],
    "curly": lambda: [Win("*b - Notepad", [El("Button", "Don\u2019t save")])],
    "other language": lambda: [Win("*b - Notepad", [El("Window", "Notepad"), El("Button", "Nicht speichern")])],
    "save as": lambda: [Win("*b - Notepad", [El("Window", "Save As"), El("Edit", "File name:", value="x")])],
}


@pytest.mark.parametrize("case", PROMPTS)
def test_any_open_dialog_stops_closing_and_typing(case):
    from platform_adapters import text_editor_adapter as mod
    t = _notepad(None)
    t.open_app = lambda: True
    with mock.patch("platform_adapters.verify._uia_desktop", return_value=desk(*PROMPTS[case]())), \
            mock.patch.object(mod.sys, "platform", "win32"), mock.patch("time.sleep"), \
            mock.patch.object(ui, "typing_in_text", return_value=True), \
            mock.patch("platform_adapters.verify.wait_for_title", return_value="x"), \
            mock.patch("platform_adapters.verify.document_text", return_value="text"):
        assert t.close_app() is False
        assert t.send_message("", "shopping list") is False
    t.backend.close_window.assert_not_called()
    t.backend.type_text.assert_not_called()


def test_nothing_is_typed_when_the_cursor_is_not_in_the_text():
    from platform_adapters import text_editor_adapter as mod
    t = _notepad(None)
    t.open_app = lambda: True
    with mock.patch("platform_adapters.verify._uia_desktop", return_value=desk(Win("a - Notepad", []))), \
            mock.patch.object(mod.sys, "platform", "win32"), mock.patch("time.sleep"), \
            mock.patch.object(ui, "typing_in_text", return_value=False), \
            mock.patch("platform_adapters.verify.wait_for_title", return_value="x"), \
            mock.patch("platform_adapters.verify.document_text", return_value="text"):
        assert t.send_message("", "x") is False
    t.backend.type_text.assert_not_called()


def test_tab_key_is_not_sent_if_the_front_window_changes_while_reading():
    from platform_adapters.browser_adapter import BrowserAdapter
    b = BrowserAdapter.__new__(BrowserAdapter)
    b.dry_run, b.backend, b.log_action = False, mock.Mock(), mock.Mock()
    with mock.patch("platform_adapters.verify.front_process", side_effect=["chrome", "winword"]):
        assert b.close_tab() is False
    b.backend.hotkey.assert_not_called()


def test_a_screen_that_cannot_be_read_is_not_unchanged():
    hit = []
    w = Win("EMR", [El("Button", "Delete", on=lambda: hit.append(1)), El("Edit", "Note", value="")])
    with mock.patch.object(ui, "snapshot", return_value=()):
        t, _ = ui.aim("emr", "delete", ui.PRESSABLE, desk(w))
        n, _ = ui.aim("emr", "note", ui.TYPEABLE, desk(w))
        assert ui.press(t, desk(w), 0).ok is False and ui.type_into(n, "x", desk(w)).ok is False
    assert hit == []


@pytest.mark.parametrize("label", ["INR", "BID", "Top up fluids"])
def test_medical_words_are_not_taken_for_money(label):
    assert ui.aim("shop", label, ui.PRESSABLE, desk(Win("Shop", [El("Button", label)])))[0] is not None


def test_close_tab_in_another_app_does_not_close_the_app():
    from AgentCore.intent_router import IntentRouter
    r = IntentRouter()
    for said in ("close tab in notepad", "close my tab in notepad", "close the notepad tab", "close all tabs in notepad",
                 "close the current tab in notepad", "can you close the tab in notepad", "please close the notepad tabs",
                 "kindly close the tab in notepad", "just close the tab in notepad", "in notepad close the tab",
                 "quit the tab in notepad", "close all tabs", "close all chrome tabs", "close tab in edge"):
        got = r.classify(said)
        assert got.handler == "action_no_adapter", said
        assert "didn't close anything" in got.extracted_entities["gate_result"].message


@pytest.mark.parametrize("said", ["close tab", "close this tab", "please close the current tab", "close my tab.",
                                  "can you close the tab in chrome", "close the chrome tab", "close tab in the browser"])
def test_close_one_chrome_tab_still_works(said):
    from AgentCore.intent_router import IntentRouter
    with mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        got = IntentRouter().classify(said)
    i = got.extracted_entities["resolved_intent"]
    assert (i.adapter, i.action) == ("browser", "close_tab")


def test_closing_an_app_is_not_mistaken_for_a_tab():
    from AgentCore.intent_router import IntentRouter
    with mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        i = IntentRouter().classify("close notepad").extracted_entities["resolved_intent"]
    assert (i.adapter, i.action) == ("text_editor", "close_app")


# ---- review of 81ada6c5 ----
def _calculator(*extra):
    return Win("Calculator", [El("Window", "Calculator", cls="Windows.UI.Core.CoreWindow"),
                              El("Window", "", cls="ApplicationFrameTitleBarWindow"), El("Button", "Seven"), *extra])


def test_an_ordinary_windows_11_app_window_is_not_a_dialog():
    assert ui.dialog_open("Calculator", desk(_calculator())) is False
    assert ui.dialog_open("Calculator", desk(_calculator(El("Window", "Calculator", cls="#32770")))) is True


@pytest.mark.parametrize("cls", ["SplitViewPane", "MMCChildFrm", "Microsoft.UI.Xaml.Controls.TeachingTip"])
def test_other_ordinary_inner_windows_are_not_dialogs(cls):
    assert ui.dialog_open("Settings", desk(Win("Settings", [El("Window", "", cls=cls)]))) is False


def test_a_press_that_errors_is_not_reported_as_not_done():
    def boom():
        raise OSError("COM error")
    d = desk(Win("Shop", [El("Button", "Save", on=boom)]))
    out = press("shop", "Save", d)
    assert out.ok is False and out.verified is None and "can't tell if it worked" in out.text


def test_a_covered_window_is_not_reported_missing():
    t = _notepad(None)
    t.backend.close_window.return_value = False
    with mock.patch.object(ui, "dialog_open", return_value=False):
        with mock.patch("platform_adapters.verify.window_titles", return_value=["Untitled - Notepad"]):
            assert t.close_app() is False and "another window" in t.last_report
        with mock.patch("platform_adapters.verify.window_titles", return_value=["Paint"]):
            assert t.close_app() is False and "couldn't find Notepad" in t.last_report


def _calculate(displays, front=(True, True)):
    from platform_adapters.calculator_adapter import CalculatorAdapter
    a = CalculatorAdapter(logger=mock.Mock(), backend=mock.Mock())
    a.open_app = lambda: True
    a.backend.activate_window.side_effect = list(front)
    a._in_front = lambda: True
    order, seq = [], list(displays)

    def shown():
        order.append("look")
        return seq.pop(0) if len(seq) > 1 else seq[0]
    a.backend.type_text.side_effect = lambda t: order.append(t)
    with mock.patch("platform_adapters.verify.calculator_display", side_effect=shown), \
            mock.patch("sys.platform", "win32"), mock.patch("time.sleep"):
        return a, a.calculate("", "12 * 8"), order


def test_calculator_waits_until_it_takes_keys():
    # Windows 11, run 51084607226: typed at once, the keys were lost, it showed 0.
    a, ok, order = _calculate([None, None, None, 0.0, 0.0, 96.0])
    assert ok is True and a.last_verified is True
    assert order.index("12*8") == 4  # three "not ready", one "ready", then the keys


def test_calculator_types_nothing_if_covered_while_waiting():
    a, ok, order = _calculate([None, 0.0], front=(True, False))
    assert ok is False and "12*8" not in order and "96" in a.last_report


def test_windows_11_calculator_closes():
    from platform_adapters.calculator_adapter import CalculatorAdapter
    backend = mock.Mock()
    a = CalculatorAdapter(logger=mock.Mock(), backend=backend)
    with mock.patch("platform_adapters.verify._uia_desktop", return_value=desk(_calculator())), \
            mock.patch("platform_adapters.verify.window_titles", side_effect=[["Calculator"], []]), \
            mock.patch("sys.platform", "win32"), mock.patch("time.sleep"):
        assert a.close_app() is True
    backend.close_window.assert_called_once()
    assert a.last_verified is True


@pytest.mark.parametrize("label", ["Top-up", "Top up", "Top up 500", "Top up mobile", "Top up now", "Rs 500", "Rs. 500",
                                   "INR 500", "500 INR", "Send Rs 500", "Bid", "Bid now", "Place a bid", "Place bid",
                                   "Confirm bid", "Submit bid", "Increase bid", "Auto bid", "Quick bid", "Swift bid", "AUTO BID", "Bids", "Proceed to book", "Pay \u20b9500"])
def test_money_buttons_are_for_the_person(label):
    d = desk(Win("Shop", [El("Button", label)]))
    assert ui.aim("shop", label, ui.PRESSABLE, d) == (None, ui._REFUSED)
    assert ui.aim("shop", label.lower(), ui.PRESSABLE, d) == (None, ui._REFUSED)


def test_a_failed_first_read_is_not_a_screen_that_changes_by_itself():
    hit = []
    w = Win("EMR", [El("Text", "Asha"), El("Button", "Delete", on=lambda: hit.append(1))])
    t, _ = ui.aim("emr", "delete", ui.PRESSABLE, desk(w))
    w.kids[0] = El("Text", "Ramesh")
    real, reads = ui.snapshot, []

    def flaky(win):
        reads.append(1)
        return () if len(reads) == 1 else real(win)
    with mock.patch.object(ui, "snapshot", side_effect=flaky):
        out = ui.press(t, desk(w), 0)
    assert out.ok is False and out.code == "unreadable" and hit == []


@pytest.mark.parametrize("front,want", [("whatsapp", False), ("", False)])
def test_text_focus_must_be_in_the_right_program(front, want):
    with mock.patch("platform_adapters.verify.front_process", return_value=front):
        assert ui.typing_in_text("notepad") is want


def test_a_window_that_cannot_be_checked_is_not_typed_into_or_closed():
    from platform_adapters import text_editor_adapter as mod
    t = _notepad(None)
    t.open_app = lambda: True
    with mock.patch.object(ui, "dialog_open", return_value=None), \
            mock.patch.object(mod.sys, "platform", "win32"), mock.patch("time.sleep"), \
            mock.patch.object(ui, "typing_in_text", return_value=True), \
            mock.patch("platform_adapters.verify.wait_for_title", return_value="x"), \
            mock.patch("platform_adapters.verify.document_text", return_value="text"):
        assert t.close_app() is False and "can't see whether" in t.last_report
        assert t.send_message("", "x") is False
    t.backend.close_window.assert_not_called()
    t.backend.type_text.assert_not_called()


def _save(dialogs, in_text=(True, True, True), titles=(), name="report.txt"):
    from platform_adapters import text_editor_adapter as mod
    t = _notepad(None)
    clock = iter(range(0, 1000))
    seq = list(dialogs)
    with mock.patch.object(ui, "dialog_open", side_effect=lambda *a: seq.pop(0) if len(seq) > 1 else seq[0]), \
            mock.patch.object(ui, "typing_in_text", side_effect=list(in_text)), \
            mock.patch.object(mod.sys, "platform", "win32"), mock.patch("time.sleep"), \
            mock.patch("time.time", side_effect=lambda: next(clock)), \
            mock.patch("platform_adapters.verify.window_titles", side_effect=chain([["Untitled - Notepad"]], repeat(list(titles)))):
        return t, t.save_file(name)


def test_save_as_types_the_name_only_into_the_save_box():
    t, ok = _save([False, True, False], titles=["report.txt - Notepad"])
    assert ok is True and t.last_verified is True
    t.backend.type_text.assert_called_once_with("report.txt")


def test_saving_a_note_that_has_a_file_never_types_the_name_into_the_note():
    t, ok = _save([False])
    t.backend.type_text.assert_not_called()
    assert t.last_verified is None and "didn't use" in t.last_report


@pytest.mark.parametrize("dialogs,in_text", [([True], (True, True, True)), ([None], (True, True, True)), ([False, True], (False,)),
                                             ([False, True], (True, False))])
def test_save_types_nothing_when_unsure(dialogs, in_text):
    t, ok = _save(dialogs, in_text)
    assert ok is False
    t.backend.type_text.assert_not_called()


def test_another_note_with_a_similar_name_is_not_the_saved_one():
    t, ok = _save([False, True, False], (True, True, True), titles=["notes from monday.txt - Notepad"], name="note")
    assert ok is False
    t, ok = _save([False, True, False], (True, True, True), titles=["note.txt - Notepad"], name="note")
    assert ok is True


def test_a_name_already_on_screen_does_not_prove_a_save():
    from platform_adapters import text_editor_adapter as mod
    t = _notepad(None)
    with mock.patch.object(ui, "dialog_open", side_effect=[False, True, False, False]), \
            mock.patch.object(ui, "typing_in_text", return_value=True), \
            mock.patch.object(mod.sys, "platform", "win32"), mock.patch("time.sleep"), \
            mock.patch("platform_adapters.verify.window_titles", return_value=["note.txt - Notepad"]):
        t.save_file("note")
    assert t.last_verified is None and "can't tell" in t.last_report


def test_line_breaks_are_never_typed():
    t, _ = _save([False, True, False], titles=[], name="a\nb.txt")
    t.backend.type_text.assert_called_once_with("a b.txt")
    from platform_adapters import text_editor_adapter as mod
    t = _notepad(None)
    t.open_app = lambda: True
    with mock.patch.object(ui, "dialog_open", return_value=False), \
            mock.patch.object(mod.sys, "platform", "win32"), mock.patch("time.sleep"), \
            mock.patch.object(ui, "typing_in_text", return_value=True), \
            mock.patch("platform_adapters.verify.wait_for_title", return_value="x"), \
            mock.patch("platform_adapters.verify.document_text", return_value="text"):
        t.send_message("", "bed 4\r\nstable")
    t.backend.type_text.assert_called_once_with("bed 4 stable")


@pytest.mark.parametrize("label", ["Aspirin 75 mg bid", "Metformin 500mg bid", "Tab 1 tablet bid", "BID"])
def test_a_dose_twice_a_day_is_not_an_auction(label):
    assert ui.aim("shop", label, ui.PRESSABLE, desk(Win("Shop", [El("Button", label)])))[0] is not None


def test_save_stops_if_something_else_comes_to_the_front_while_typing():
    t, ok = _save([False, True, False], (True, True, False), titles=["report.txt - Notepad"])
    assert ok is False
    t.backend.press.assert_not_called()


def test_no_enter_if_something_else_comes_to_the_front_while_typing_a_note():
    from platform_adapters import text_editor_adapter as mod
    t = _notepad(None)
    t.open_app = lambda: True
    with mock.patch.object(ui, "dialog_open", return_value=False), \
            mock.patch.object(mod.sys, "platform", "win32"), mock.patch("time.sleep"), \
            mock.patch.object(ui, "typing_in_text", side_effect=[True, False]), \
            mock.patch("platform_adapters.verify.wait_for_title", return_value="x"), \
            mock.patch("platform_adapters.verify.document_text", return_value="text"):
        assert t.send_message("", "see bed 4") is False
    t.backend.type_text.assert_called_once()
    t.backend.press.assert_not_called()
    assert "without pressing Enter" in t.last_report


def test_a_save_question_beside_the_tip_bubble_is_still_seen():
    tip = El("Window", "What's new", cls="Microsoft.UI.Xaml.Controls.TeachingTip")
    for real in (El("Window", "Notepad", cls="ContentDialog"), El("Button", "Don't save"), El("Window", "x", cls="Popup")):
        assert ui.dialog_open("Notepad", desk(Win("a - Notepad", [tip, real]))) is True


def test_text_that_shows_a_moment_late_is_still_seen():
    from platform_adapters import text_editor_adapter as mod
    t = _notepad(None)
    t.open_app = lambda: True
    with mock.patch.object(ui, "dialog_open", return_value=False), \
            mock.patch.object(mod.sys, "platform", "win32"), mock.patch("time.sleep"), \
            mock.patch.object(ui, "typing_in_text", return_value=True), \
            mock.patch("platform_adapters.verify.wait_for_title", return_value="x"), \
            mock.patch("platform_adapters.verify.document_text",
                       side_effect=["old", "old shopping", "old shopping", "old shopping list"]):
        assert t.send_message("", "shopping list") is True
    assert t.last_verified is True


def test_dialog_found_names_the_kind_never_the_text():
    d = desk(Win("Notepad", [El("Window", "Save Asha Devi.txt?", cls="#32770")]))
    assert ui.dialog_found("Notepad", d) == "Window #32770"
    assert ui.dialog_found("Notepad", desk(Win("Notepad", []))) == ""


def test_save_that_cannot_be_seen_is_not_called_saved():
    t, ok = _save([False, True, True], titles=["Untitled - Notepad"])
    assert ok is False and t.last_verified is False
