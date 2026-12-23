"""The person chooses what JARVIS may do without asking (owner's order, 23 Dec 2026):
"ask every time" is the default, "auto" needs a yes, and some steps always ask.
GitHub is contacted for the word list only with permission."""
import json
from unittest import mock

import pytest

from AgentCore import agent_loop, permissions, vocabulary
from AgentCore.intent_router import IntentRouter
from tests.test_agent_supervised import NOTE, Connector, _talk
from tests.test_vocabulary import WEEK, _list, _online

DAY = 24 * 3600


@pytest.fixture(scope="module")
def router():
    return IntentRouter()


def _say(router, text, answer=None):
    r = router.skills.run(text)
    return r.confirm() if answer == "yes" and r.confirm else r


# ------------------------------------------------------------ the choice itself

def test_ask_every_time_is_the_default_and_a_broken_file_means_ask():
    assert permissions.get("agent") == permissions.get("words") == "ask" and agent_loop.mode() == "supervised"
    for broken in ("{half", "[]", '{"agent": "yolo", "words": 1}', '"auto"', "null"):
        permissions.file().write_text(broken, encoding="utf-8")
        assert permissions.get("agent") == permissions.get("words") == "ask"


@pytest.mark.parametrize("words", ["switch to auto mode", "auto mode", "turn on auto mode", "please switch to auto", "go to auto mode", "set your permissions to auto",
                                   "change to automatic mode", "turn auto mode on", "don't ask me every time", "switch to otto mode"])
def test_auto_needs_a_yes(router, words):
    got = router.classify(words)
    assert got.extracted_entities.get("skill") == "permissions_auto"
    r = router.skills.run(words)
    assert r.confirm is not None and permissions.get("agent") == "ask"
    assert r.confirm().ok and permissions.get("agent") == "auto" and agent_loop.mode() == "auto"


@pytest.mark.parametrize("words", ["ask me every time", "ask every time", "switch to ask every time", "turn off auto mode", "stop auto mode", "switch back to ask me every time",
                                   "always ask me before every step", "turn auto mode off", "ask me first"])
def test_going_back_to_asking_happens_at_once(router, words):
    permissions.choose("agent", "auto")
    r = router.skills.run(words)
    assert r.confirm is None and r.ok and permissions.get("agent") == "ask"


@pytest.mark.parametrize("words", ["switch to plan only", "plan only mode", "only tell me the plan", "turn off the agent"])
def test_plan_only(router, words):
    router.skills.run(words)
    assert agent_loop.mode() == "dry_run"


@pytest.mark.parametrize("words", ["open auto cad", "type switch to auto mode in notepad", "remind me to switch to auto mode at 5 pm", "book an auto", "search auto mode on google",
                                   "send auto mode is on to mom on whatsapp", "what is auto mode in a camera", "plan only one patient today", "ask mom every time", "update the patient list",
                                   "how old is the patient"])
def test_other_sentences_never_touch_the_permissions(router, words):
    skill = str(router.classify(words).extracted_entities.get("skill") or "")
    assert not skill.startswith(("permissions_", "words_"))


def test_it_says_what_it_may_do(router):
    said = _say(router, "what are your permissions").text
    assert "ask every time" in said and "only after your yes" in said
    permissions.choose("agent", "auto")
    said = _say(router, "which mode are you in").text
    assert "auto" in said and "messages to people" in said


def test_the_change_is_recorded(router):
    with mock.patch("AgentCore.skills.permissions.audit_skill", return_value="") as audit:
        _say(router, "switch to auto mode", "yes")
    assert audit.call_args.args[:3] == ("permissions", "set_agent", "auto") and audit.call_args.args[4] is True


def test_a_choice_that_cannot_be_kept_is_not_called_done(router):
    with mock.patch.object(permissions, "choose", side_effect=PermissionError):
        r = _say(router, "switch to auto mode", "yes")
    assert not r.ok and "nothing changed" in r.text and permissions.get("agent") == "ask"


def test_the_flag_is_the_most_that_can_be_chosen(tmp_path):
    permissions.choose("agent", "auto")
    for flag, means in (("dry_run", "dry_run"), ("supervised", "supervised"), ("auto", "auto"), ("limited", "dry_run"), ("everything", "dry_run")):
        f = tmp_path / "flag.yaml"
        f.write_text(f"mode: {flag}\n")
        with mock.patch.object(agent_loop, "FLAG_FILE", f):
            assert agent_loop.mode() == means
    permissions.choose("agent", "off")
    assert agent_loop.mode() == "dry_run"


@pytest.mark.parametrize("job,unknown", [("open notepad and then dance", "dance"), ("open notepad and call mom", "call mom"), ("open notepad and then sort the files", "sort the files")])
def test_a_step_nobody_can_do_is_said_not_dropped(job, unknown):
    for mode in ("supervised", "auto"):
        n, _, spoken = _talk(job, "yes", mode=mode)
        assert n.calls == [] and any(unknown in t and "I haven't done any of it" in t for t in spoken)


@pytest.mark.parametrize("job,steps", [("open notepad and calculator", ["open_app", "open_app"]), ("open notepad and then the calculator", ["open_app", "open_app"])])
def test_two_apps_in_one_order_are_both_opened(job, steps):
    n, c, _ = _talk(job, "yes")
    assert [x[0] for x in n.calls + c.calls] == steps


@pytest.fixture(autouse=True)
def _fresh_start_menu():
    agent_loop._start_apps_seen[:] = [0.0, []]


START = [{"Name": "Paint", "AppID": "paint!App"}, {"Name": "Command Prompt", "AppID": "cmd"}, {"Name": "Snipping Tool", "AppID": "snip!App"}]


@pytest.mark.parametrize("seen,ends", [(True, "All 2 steps are done"), (None, "couldn't see for certain")])
def test_an_app_without_a_connector_can_be_a_step(seen, ends):
    from platform_adapters import any_app
    opened = []
    out = lambda text, *a, **k: opened.append(text) or any_app.Outcome(True, seen, "Paint is open.", "opened")
    with mock.patch("platform_adapters.start_apps.list_start_apps", return_value=START), mock.patch.object(any_app, "open_from_words", side_effect=out):
        n, _, spoken = _talk("open notepad and then open paint", mode="auto")
    assert [x[0] for x in n.calls] == ["open_app"] and opened == ["open paint"] and any(ends in t for t in spoken)


@pytest.mark.parametrize("text,steps", [
    ("open paint and snipping tool", ["open paint", "open snipping tool"]), ("open whatsapp and paint", ["open whatsapp", "open paint"]),
    ("open notepad, type bed four stable, and then close it in notepad", None), ("open notepad, type bed four is stable", ["open notepad", "type bed four is stable"]),
    ("open snip and sketch", ["open snip and sketch"]), ("open paint and dreams", ["open paint", "dreams"]),
])
def test_names_and_commas(text, steps):
    apps = START + [{"Name": "Snip & Sketch", "AppID": "sketch"}]
    with mock.patch("platform_adapters.start_apps.list_start_apps", return_value=apps):
        got = agent_loop.split_steps(text)
    assert got == steps if steps else got[:1] == ["open notepad"]


def test_words_after_the_name_are_not_dropped():
    n, _, spoken = _talk("open notepad nicely with bells and then open calculator", "yes")
    assert n.calls == [] and any("not sure what you mean by the step 'open notepad nicely" in t for t in spoken)


def test_another_apps_name_never_lands_on_the_app_before():
    """"open notepad and then close paint" was planned as closing Notepad."""
    for job in ("open notepad and then close paint", "open notepad and then open paint"):
        n, _, spoken = _talk(job, "yes", "yes")
        assert n.calls == [] and any("I haven't done any of it" in t for t in spoken)
    n, _, _ = _talk("open notepad and then close it", "yes", "yes")
    assert [x[0] for x in n.calls] == ["open_app", "close_app"]


@pytest.mark.parametrize("app,why", [("command prompt", "I don't open Command Prompt"), ("photoshop", "")])
def test_a_command_window_or_an_unknown_app_stops_the_plan(app, why):
    with mock.patch("platform_adapters.start_apps.list_start_apps", return_value=START):
        n, _, spoken = _talk(f"open notepad and then open {app}", "yes", mode="auto")
    assert n.calls == [] and any("I haven't done any of it" in t and why in t for t in spoken)


@pytest.mark.parametrize("text", ["tell me a joke and then another", "what is asthma and then what is copd", "type if pressure drops then open the valve in notepad", "remind me to eat and then sleep at 5 pm", "send notepad and calculator to mom on whatsapp", "type told mom on whatsapp and then slept in notepad",
                                  "type told mom on whatsapp and then check the pulse in notepad", "send hi to mom on whatsapp and then call the relatives", "type call me and press here in notepad", "how do I restart it and clear the cache", "what is triage and then call the doctor", "search word and excel on google"])
def test_chat_and_dictation_are_not_cut(text):
    assert not agent_loop.is_multi_step(text)


@pytest.mark.parametrize("job", ["open notepad and then switch to auto mode", "turn on auto mode and then open notepad", "open notepad and then update your word list"])
def test_a_plan_can_never_change_the_permissions(job):
    n, _, _ = _talk(job, "yes", "yes", "yes")
    assert permissions.get("agent") == "ask" and n.calls == []


def test_a_phone_can_never_change_the_permissions(router):
    from AgentCore.remote import gate
    login = mock.Mock(**{"is_paired.return_value": True, "is_open.return_value": True})
    g = gate.Gate(login, router, mock.Mock(), mock.Mock(), now=lambda: 0)
    for text in ("switch to auto mode", "ask me every time", "turn off the agent", "update your word list", "update your words automatically"):
        assert g.answer(gate.Asked(1, True, text, 0)) == gate.NOT_FROM_A_PHONE
        assert g.answer(gate.Asked(1, True, "yes", 0)) in (gate.NOT_FROM_A_PHONE, None) or permissions.get("agent") == "ask"
    assert not g.run_skill.called and permissions.get("agent") == permissions.get("words") == "ask"


# ------------------------------------------------------------ auto at work

def test_auto_does_the_job_without_a_question():
    n, _, spoken = _talk(NOTE, mode="auto")
    assert [c[0] for c in n.calls] == ["open_app", "send_message"] and "patient in bed four is stable" in n.calls[1]
    assert not any("Say yes or no" in t for t in spoken) and any(t.startswith("I'm starting, 2 steps: 1, open notepad; 2, type") for t in spoken)


def test_auto_still_says_when_it_could_not_see_the_result():
    n, c, spoken = _talk("open notepad and then open calculator", mode="auto", notepad=Connector(seen=None, text="I asked for Notepad."))
    assert c.calls == [] and any("couldn't see for certain" in t for t in spoken)


@pytest.mark.parametrize("job,asks", [
    ("open notepad and then close notepad", True), ("open notepad and then save notepad to round.txt", True), ("open notepad and then send hi to mom on whatsapp", True),
    ("open notepad and then read my whatsapp messages", True), ("open notepad and then next patient", True), ("open notepad and then clear my reminders", True),
    ("open notepad and then click Save in Paint", True), ("open notepad and then generate an image of a heart", True), ("open notepad and then print the page in notepad", True),
    ("open notepad and then open whatsapp every day at 9 am", True),
    ("open notepad and then open calculator", False), ("open calculator and then calculate 2 plus 2", False), ("open notepad and then set volume to 30", False),
    ("open notepad and then remind me to call the lab at 5 pm", False), ("open notepad and then search asthma on google", False),
])
def test_what_auto_asks_about(router, job, asks):
    with mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        p = agent_loop.plan(job, router)
    if asks:
        assert not p.ok or not p.steps[-1].free_in_auto
    else:
        assert p.ok and p.steps[-1].free_in_auto, p.problem


def test_auto_asks_just_before_such_a_step():
    n, _, spoken = _talk("open notepad and then close notepad", "no", mode="auto")
    assert [c[0] for c in n.calls] == ["open_app"] and any("I'll ask you before step 2" in t for t in spoken) and any(t.startswith("Step 2 of 2: close") for t in spoken)


@pytest.mark.parametrize("mode", ["auto", "supervised"])
def test_holding_escape_stops_the_plan(mode):
    import jarvis
    held = iter([False, True, True])
    with mock.patch.object(jarvis, "_escape_held", side_effect=lambda: next(held)):
        n, c, spoken = _talk("open notepad and then open calculator", "yes", mode=mode)
    assert len(n.calls) == 1 and c.calls == [] and any("I was told to stop. I stopped there. Not done: open calculator." in t for t in spoken)


def test_messages_ask_in_auto_too():
    asked = []
    p = agent_loop.Plan("x", [agent_loop.Step("send hi to mom", "t", agent_loop.MESSAGE_PEOPLE, False)])
    end = agent_loop.run(p, lambda s: agent_loop.Done(True, True, "Sent."), lambda q: asked.append(q), lambda t: None, auto=True)
    assert len(asked) == 1 and "not step 1" in end


# ------------------------------------------------------------ the word list

@pytest.fixture
def words(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_WORDS_DIR", str(tmp_path / "words"))
    monkeypatch.delenv("JARVIS_WORDS_UPDATE", raising=False)
    monkeypatch.setattr(vocabulary, "_made_at", lambda: 0.0)  # an old list
    return tmp_path / "words"


def test_a_fresh_list_is_not_asked_about(tmp_path, monkeypatch):
    from datetime import datetime
    monkeypatch.setenv("JARVIS_WORDS_DIR", str(tmp_path / "words"))
    monkeypatch.delenv("JARVIS_WORDS_UPDATE", raising=False)
    made = datetime.fromisoformat(vocabulary.current()["made"]).timestamp()
    assert not vocabulary.should_ask(now=made + 6 * DAY) and vocabulary.should_ask(now=made + 7 * DAY) and vocabulary.should_ask(needed=True, now=made + DAY)


def test_by_default_nothing_connects(words):
    with mock.patch.object(vocabulary, "_fetch") as fetch:
        assert vocabulary.refresh_in_background() is None and vocabulary.refresh() == "off"
    fetch.assert_not_called()


def test_with_the_standing_permission_it_looks_by_itself(words):
    permissions.choose("words", "auto")
    with _online(_list("2099-01-01"), "2099-01-01"):
        vocabulary.refresh_in_background().join(10)
    assert vocabulary.current()["made"] == "2099-01-01"


def test_when_it_asks(words):
    ask = vocabulary.should_ask
    assert ask(now=WEEK)
    vocabulary.asked(refused=False, now=WEEK)  # nobody answered: tomorrow again
    assert not ask(now=WEEK + 60) and ask(now=WEEK + DAY)
    vocabulary.asked(refused=True, now=WEEK + DAY)  # a no: not for a week
    assert not ask(now=WEEK + 3 * DAY) and not ask(needed=True, now=WEEK + 3 * DAY) and ask(now=WEEK + 8 * DAY)
    with _online(_list("2099-01-01"), "2099-01-01"):
        vocabulary.look(now=30 * DAY)
    assert not ask(now=33 * DAY) and ask(needed=True, now=33 * DAY) and ask(now=37 * DAY)
    for choice in ("auto", "off"):
        permissions.choose("words", choice)
        assert not ask(now=99 * DAY)


@pytest.mark.parametrize("reply,connects,after", [("yes", True, "Thank you. One moment."), ("no", False, "Okay, I didn't connect."), ("", False, "Okay, I didn't connect."), ("hmm what", False, "Okay, I didn't connect.")])
def test_the_question_comes_when_the_work_is_over(words, reply, connects, after):
    with _online(_list("2099-01-01"), "2099-01-01") as fetch:
        _, _, spoken = _talk("open notepad", "goodbye", reply, "")
    assert bool(fetch.call_count) is connects
    at = next(i for i, t in enumerate(spoken) if "May I connect to GitHub" in t)
    assert "Goodbye." in spoken[:at] and spoken[at + 1] == after
    assert (vocabulary.current()["made"] == "2099-01-01") is connects


def test_a_false_wake_up_asks_nothing(words):
    with mock.patch.object(vocabulary, "_fetch") as fetch:
        _, _, spoken = _talk()
    assert not any("GitHub" in t for t in spoken) and not fetch.called


@pytest.mark.parametrize("text", ["update your word list", "update the medicine list now", "get the newest word list", "refresh your vocabulary", "look for new medicine names", "update the registry"])
def test_an_order_is_a_permission_for_once(router, words, text):
    assert router.classify(text).extracted_entities.get("skill") == "words_update"
    with _online(_list("2099-01-01"), "2099-01-01"):
        r = router.skills.run(text)
    assert r.ok and "1 January 2099" in r.text and permissions.get("words") == "ask"


def test_after_never_even_an_order_is_checked_first(router, words):
    _say(router, "never update your word list")
    with _online(_list("2099-01-01"), "2099-01-01") as fetch:
        r = router.skills.run("update your word list")
        assert r.confirm is not None and not fetch.called
        assert r.confirm().ok and fetch.called
    assert permissions.get("words") == "off"


def test_looking_by_itself_needs_a_yes_and_can_be_taken_back(router, words):
    r = router.skills.run("update your words automatically")
    assert r.confirm is not None and permissions.get("words") == "ask"
    r.confirm()
    assert permissions.get("words") == "auto"
    assert _say(router, "ask me before updating your word list").ok and permissions.get("words") == "ask"


def test_no_internet_is_said_plainly(router, words):
    with mock.patch.object(vocabulary, "_fetch", side_effect=ConnectionError):
        r = router.skills.run("update your word list")
    assert not r.ok and "couldn't reach GitHub" in r.text


def test_the_switch_on_the_pc_wins(router, words, monkeypatch):
    permissions.choose("words", "auto")
    monkeypatch.setenv("JARVIS_WORDS_UPDATE", "0")
    with mock.patch.object(vocabulary, "_fetch") as fetch:
        assert not router.skills.run("update your word list").ok and vocabulary.refresh() == "off" and not vocabulary.should_ask()
    fetch.assert_not_called()


def test_how_old_the_list_is(router, words):
    assert "words." in _say(router, "how old is your word list").text


def test_both_choices_are_kept_side_by_side():
    permissions.choose("words", "off")
    permissions.choose("agent", "auto")
    assert json.loads(permissions.file().read_text()) == {"agent": "auto", "words": "off"}
