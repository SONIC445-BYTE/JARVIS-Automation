"""What JARVIS remembers about the person: kept only when said, shown and forgotten when asked."""
import json
from datetime import datetime

import pytest

from AgentCore import about_you as A
from AgentCore import agent_loop, jobs
from tests.test_agent_supervised import _talk


@pytest.fixture(autouse=True)
def _menu(monkeypatch):
    monkeypatch.setattr(agent_loop, "_start_apps", lambda: [{"Name": n, "AppID": n} for n in ("Paint",)])


def _said(*turns, **kw):
    return _talk(*turns, **kw)[2]


def test_nothing_is_known_at_first_and_asking_makes_no_file():
    assert _said("what do you remember about me")[0].startswith("I don't remember anything about you.")
    assert not (jobs.folder() / "memory_store.json").exists()


@pytest.mark.parametrize("said,name", [("call me ayan", "Ayan"), ("my name is doctor ayan mukhopadhyay", "Doctor Ayan Mukhopadhyay"), ("please call me dr ayan", "Dr Ayan")])
def test_your_name(said, name):
    assert _said(said, "what is my name") == [f"Okay, {name}.", f"I call you {name}."]
    assert name in _said("good morning")[0]


@pytest.mark.parametrize("said", ["call me back", "call me at 5 pm", "call me when he is here", "call me tomorrow", "call me an ambulance", "call mom", "my name is on the list of patients for today"])
def test_what_is_no_name(said):
    assert not agent_loop._skill_for(said).startswith("about")


def test_the_city_is_used_for_the_weather(monkeypatch):
    from AgentCore.skills import weather
    asked = []
    monkeypatch.setattr(weather, "get_weather", lambda place, http: asked.append(place) or weather.SkillResult("ok"))
    skill = weather.make_skills()[0]
    ask = lambda: skill.handler(skill.patterns[0].match("what is the weather") if hasattr(skill.patterns[0], "match") else __import__("re").match(skill.patterns[0], "what is the weather", 2), "")  # noqa: E731
    assert "my city is" in ask().text and asked == []
    _said("my city is jhargram")
    ask()
    assert asked == ["Jhargram"]


def test_your_own_word_for_an_app():
    assert _said("when i say browser i mean chrome")[0] == "Okay. When you say 'open browser', I'll open Chrome."
    for said, order in (("open the browser", "open Chrome"), ("close my browser please", "close Chrome please"), ("open notepad and then open browser", "open notepad and then open Chrome"),
                        ("type open the browser", "type open the browser"), ("open browser history", "open browser history"), ("search for a browser", "search for a browser")):
        assert A.in_your_words(said) == order


def test_a_word_goes_the_usual_way_with_its_questions():
    _said("when i say board i mean notepad")
    n, _, spoken = _talk("open the board and then open calculator", "no")
    assert n.calls == [] and spoken[0].startswith("Here's my plan, 2 steps: 1, open Notepad; 2, open calculator.")
    assert [c[0] for c in _talk("open the board")[0].calls] == ["open_app"]


@pytest.mark.parametrize("said,why", [("when i say notepad i mean calculator", "already the name of an app"), ("when i say paint i mean notepad", "already the name of an app"), ("when i say browser i mean firebird nine", "don't know an app called")])
def test_words_that_are_not_taken(said, why):
    assert why in _said(said)[0] and A.AboutYou().all() == {}


def test_everything_is_shown_and_one_thing_forgotten():
    jobs.Jobs().keep(jobs.Job("morning round", ["open notepad", "open calculator"]))
    spoken = _said("call me ayan", "my city is jhargram", "when i say browser i mean chrome", "what do you remember about me", "forget my city", "forget my word browser", "forget my name", "forget my name", "what do you remember about me")
    today = datetime.now()
    day = f"since {today.day} {today:%B}"
    assert spoken[3].startswith(f"I remember this about you: I call you Ayan, {day}; your city is Jhargram, for the weather, {day}; when you say 'browser' you mean Chrome; 1 job: 'morning round'. Reminders,")
    assert spoken[4:8] == ["Okay, I've forgotten it."] * 3 + ["I don't remember that, so there is nothing to forget."]
    assert spoken[8].startswith("I remember this about you: 1 job: 'morning round'.")


def test_forget_everything_asks_and_then_nothing_is_left():
    jobs.Jobs().keep(jobs.Job("morning round", ["open notepad", "open calculator"]))
    for _ in range(2):
        _said("open notepad and then open calculator", "yes")
    _said("call me ayan")
    spoken = _said("forget everything about me", "no", "what do you remember about me")
    assert "It can't be brought back. Say yes or no." in spoken[0] and "how often you had the same steps done, for 1 job, as a number without the words" in spoken[2]
    assert _said("forget everything about me", "yes")[1] == "Okay, I've forgotten all of it."
    assert A.AboutYou().all() == {} and jobs.Jobs().all() == [] and jobs.Jobs().kept("often") == {}
    assert json.loads((jobs.folder() / "memory_store.json").read_text())["encrypted"]


def test_it_is_encrypted_and_a_changed_file_is_told():
    _said("call me ayan")
    f = jobs.folder() / "memory_store.json"
    assert "yan" not in f.read_text()
    data = json.loads(f.read_text())
    data["content"] = data["content"][:-8] + "AAAAAAA="
    f.write_text(json.dumps(data))
    before = f.read_bytes()
    assert "can't get at what I remember" in _said("call me asha")[0] and f.read_bytes() == before
    assert "Good" in _said("good morning")[0] and "," not in _said("good morning")[0]
    assert [c[0] for c in _talk("open notepad")[0].calls] == ["open_app"]


def test_teaching_a_job_with_i_mean():
    from AgentCore.intent_router import IntentRouter
    assert jobs.taught("when i say start my day i mean open notepad and then open calculator", IntentRouter()) == ("start my day", ["open notepad", "open calculator"], "")


def test_not_from_a_phone():
    from AgentCore.remote import gate
    assert not {s for s in gate._AT_ONCE | set(gate._AFTER_A_YES) if s.startswith("about")}
