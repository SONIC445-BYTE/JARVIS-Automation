"""Working inside any app: exact names, asks first, checks after."""
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore.skills import any_app as skill
from AgentCore.skills.base import SkillRegistry
from platform_adapters import any_app as ui


class El:
    def __init__(self, kind, name, on=None, value=None, password=False, handle=None):
        self.element_info = SimpleNamespace(control_type=kind, name=name, handle=handle, process_id=0,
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
    assert IntentRouter().classify("close tab in notepad").handler == "action_platform_unknown"
