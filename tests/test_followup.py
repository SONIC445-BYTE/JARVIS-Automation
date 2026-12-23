""""Save it", "close it": the app JARVIS worked in a moment ago. Real router and
action engine; only the connectors are fake."""
import time

import pytest

from AgentCore import followup
from tests.test_agent_supervised import Connector, _talk


@pytest.fixture(autouse=True)
def _start_menu(monkeypatch):
    """The same on every PC: Windows has Paint in its Start menu, Linux has none."""
    from AgentCore import agent_loop
    monkeypatch.setattr(agent_loop, "_start_apps", lambda: [{"Name": n, "AppID": n} for n in ("Paint", "Snipping Tool")])


def _last(name="notepad", ago=0.0):
    return followup.App(name, time.monotonic() - ago)


@pytest.mark.parametrize("said,means", [
    ("close it", "close notepad"), ("please close this now", "close notepad"), ("Save it, please", ""), ("save it please", "save notepad"), ("can you save that for me", "save notepad"),
    ("type the patient is stable", "type the patient is stable in notepad"), ("write bp one twenty over eighty", "write bp one twenty over eighty"), ("type fever in it", "type fever in notepad"),
    ("press ok in it", "press ok in notepad"),
])
def test_it_is_the_last_app(said, means):
    got = followup.order(said, _last())
    assert got == (means if not means.startswith("write") else "type bp one twenty over eighty in notepad")


@pytest.mark.parametrize("said,means", [
    # review of 71a3a6b5: these orders were written into the note, whole
    ("type hello and then save it", "type hello in notepad and then save notepad"), ("type hello and save it", "type hello in notepad and then save notepad"), ("type hello, save it please", "type hello in notepad and then save notepad"),
    ("type hello and close it", "type hello in notepad and then close notepad"), ("type hello and then open calculator", "type hello in notepad and then open calculator"),
    ("type give paracetamol and then call the next patient", "type give paracetamol in notepad and then call the next patient"), ("write a note for bed 4 and then show the discharge board", "type a note for bed 4 in notepad and then show the discharge board"),
    ("type hello and save it as fever note", "type hello in notepad and then save notepad as fever note"), ("type hello and save the file", "type hello in notepad and then save notepad"), ("type hello and save", "type hello in notepad and then save notepad"),
    ("type hello and then save", "type hello in notepad and then save notepad"), ("type hello and save it and close it", "type hello in notepad and then save notepad and then close notepad"),
    ("type hello, save it, close it", "type hello in notepad and then save notepad and then close notepad"), ("type hello and save it then close it", "type hello in notepad and then save notepad and then close notepad"),
    # review of 8e8f0a4b: the file was called "fever note and close it", and "and save it" stayed in the note
    ("type hello and save it as fever note and close it", "type hello in notepad and then save notepad as fever note and then close notepad"), ("type hello and save it as fever note, close it", "type hello in notepad and then save notepad as fever note and then close notepad"),
    ("type hello and save it and then open calculator", "type hello in notepad and then save notepad and then open calculator"), ("type hello and save it as fever note and then open calculator", "type hello in notepad and then save notepad as fever note and then open calculator"),
    ("type clean the wound and then close it and then open calculator", "type clean the wound in notepad and then close notepad and then open calculator"),
    # review of e1e209c2: "save as" is Windows' own wording
    ("type hello and save as fever note", "type hello in notepad and then save notepad as fever note"), ("type hello and save as fever note and close it", "type hello in notepad and then save notepad as fever note and then close notepad"),
    ("type hello and please save it", "type hello in notepad and then save notepad"), ("type hello and also save it", "type hello in notepad and then save notepad"), ("type hello,save it", "type hello in notepad and then save notepad"),
    ("type hello and save it as possible pneumonia", "type hello in notepad and then save notepad as possible pneumonia"), ("type hello and open calculator", "type hello in notepad and then open calculator"),
    ("type hello and save it and close it and open paint", "type hello in notepad and then save notepad and then close notepad and then open paint"),
    # review of 4392a943: the file was called "fever note and open calculator", and no calculator opened
    ("type hello and save as fever note and open calculator", "type hello in notepad and then save notepad as fever note and then open calculator"), ("type hello and save it as fever note and open paint", "type hello in notepad and then save notepad as fever note and then open paint"),
    ("type hello and save it as pain, fever and cough", "type hello in notepad and then save notepad as pain, fever and cough"),
    # and these are words of the note
    ("type give paracetamol and save as needed for pain", "type give paracetamol and save as needed for pain in notepad"),
    ("type close it with sutures", "type close it with sutures in notepad"), ("type save as much as possible", "type save as much as possible in notepad"),
    ("type give blood and save as much as possible", "type give blood and save as much as possible in notepad"), ("type tell him to stop and save as needed", "type tell him to stop and save as needed in notepad"), ("type rest and save it as needed", "type rest and save it as needed in notepad"),
    ("type rest and save energy", "type rest and save energy in notepad"), ("type he can save", "type he can save in notepad"),
    ("type stop aspirin and then start clopidogrel", "type stop aspirin and then start clopidogrel in notepad"), ("type fever and check the pulse", "type fever and check the pulse in notepad"),
    ("type leave the wound open and close it with sutures", "type leave the wound open and close it with sutures in notepad"), ("type refer to cardiology", "type refer to cardiology in notepad"), ("type he is on oxygen", "type he is on oxygen in notepad"),
])
def test_only_the_words_go_into_the_note(said, means):
    assert followup.order(said, _last()) == means


@pytest.mark.parametrize("said", [
    "type hello in notepad and then note for this patient fever", "type hello in notepad and then next patient", "type hello in notepad and then open paint", "type hello in notepad and then close it", "type hello in notepad for this patient",
    "type hello to mom on whatsapp", "type hello in excel",
    "type hello and save it in documents", "type hello and save to the desktop", "type hello and kindly do save it", "type hello and save this somewhere",
    "type hello and save as fever note and next patient", "type hello and save it as fever note and call the next patient", "type hello and save it and close it and open the wound", "type clean the wound and close it and review tomorrow",
    "type 2 diabetes treatment", "type two respiratory failure", "type hello in word", "write a letter to the dean", "close the wound", "close the window", "is it closed", "save it for later", "save the patient", "type down syndrome",
    "open it", "delete it", "send it to mom", "close it and open paint", "it", "", "what is it", "type ii error",
])
def test_other_words_stay_as_they_were(said):
    assert followup.order(said, _last()) == ""


def test_only_for_three_minutes_and_only_after_an_app():
    assert followup.order("save it", None) == followup.order("save it", _last(ago=181)) == "" and followup.order("save it", _last(ago=170)) == "save notepad"
    assert followup.order("type hello there", _last("whatsapp")) == ""  # words for a person are never guessed into a chat
    assert followup.used("") is None and followup.used("Notepad").name == "notepad"


def test_a_note_in_four_sentences():
    n, _, spoken = _talk("open notepad", "type the patient is stable", "save it", "close it", "yes")
    assert [c[0] for c in n.calls] == ["open_app", "send_message", "save_file", "close_app"]
    assert "the patient is stable" in n.calls[1] and spoken[-1] and "Close Notepad? Say yes or no." in spoken


def test_closing_it_needs_a_yes_and_ends_the_memory():
    n, _, spoken = _talk("open notepad", "close it", "no", "save it")
    assert [c[0] for c in n.calls] == ["open_app", "save_file"] and "Okay, I didn't do it." in spoken
    n, _, spoken = _talk("open notepad", "close it", "yes", "save it")
    assert [c[0] for c in n.calls] == ["open_app", "close_app"]  # nothing is left to save


def test_an_app_that_did_not_open_is_not_it():
    n, _, _ = _talk("open notepad", "save it", notepad=Connector(ok=False, text="Notepad didn't open."))
    assert [c[0] for c in n.calls] == ["open_app"]


def test_the_last_app_of_a_job_counts_too():
    n, _, _ = _talk("open notepad and type fever in notepad", "yes", "yes", "save it")
    assert [c[0] for c in n.calls] == ["open_app", "send_message", "save_file"]


def test_the_newest_app_wins():
    n, c, spoken = _talk("open notepad", "open calculator", "close it", "yes")
    assert [x[0] for x in n.calls] == ["open_app"] and [x[0] for x in c.calls] == ["open_app", "close_app"] and "Close Calculator? Say yes or no." in spoken


def _talk_with_ears(*turns):
    """Each turn: the sentence, or (sentence, doubt, the quick ear's words)."""
    import jarvis
    from unittest import mock
    real = jarvis.PersistentWakeService._conversation_loop
    ears = {t[0]: t[1:] for t in turns if isinstance(t, tuple)}

    def loop(self, *a, **k):
        listen, now = self._stt.listen_once, [None]

        def heard(*x, **y):
            now[0] = listen(*x, **y)
            return now[0]
        self._stt.listen_once = heard
        self._stt.take_doubt = lambda: ears.get(now[0], (None, None))[0]
        self._stt.take_numbers = lambda: (ears.get(now[0], (None, None))[1] or "").split() or None
        return real(self, *a, **k)
    with mock.patch.object(jarvis.PersistentWakeService, "_conversation_loop", loop):
        return _talk(*[t[0] if isinstance(t, tuple) else t for t in turns])


def test_a_note_without_an_app_gets_the_same_questions_about_names_and_doses():
    """Else "type ..." after "open notepad" would write what only one ear heard."""
    from WakeService.second_ear import Doubt
    dose = "type give digoxin 0.25 mg"
    n, _, spoken = _talk_with_ears("open notepad", (dose, None, "type give digoxin zero point one two five milligrams"), "no", "yes")
    assert "give digoxin 0.125 mg" in str(n.calls) and "0.25" not in str(n.calls) and any("check the numbers" in t for t in spoken)
    name = "type give gifts of three excellent"
    doubt = Doubt("type give".split(), "gifts of three excellent".split(), [], ["ceftriaxone"], False)
    n, _, spoken = _talk_with_ears("open notepad", (name, doubt, name.replace("three", "-")), "yes")
    assert "give ceftriaxone" in str(n.calls) and "gifts" not in str(n.calls)


def test_a_note_and_an_order_after_it_in_one_sentence():
    n, c, _ = _talk("open notepad", "type give paracetamol and then open calculator", "yes", "yes")
    assert "give paracetamol" in str(n.calls) and "calculator" not in str(n.calls) and [x[0] for x in c.calls] == ["open_app"]
    n, _, _ = _talk("open notepad", "type hello and save it", "yes", "yes", "yes")
    assert [x[0] for x in n.calls] == ["open_app", "send_message", "save_file"] and "save" not in str(n.calls[1])


def test_the_patients_number_is_checked_too():
    """Bed 14 or 40, 3 or 8 pm: a wrong number is another patient, or another time."""
    n, _, spoken = _talk_with_ears(("push token 5 to 3 pm", None, "push token five to eight pm"), "no", "no")
    assert "Did you say: push token 5 to 3 pm?" in spoken[0] and "type the numbers yourself" in spoken[-1]
    n, _, spoken = _talk_with_ears(("what is holding bed 4", None, "what is holding bed forty"))
    assert not any("check the numbers" in t for t in spoken)


@pytest.mark.parametrize("before,it", [("open notepad", "it "), ("open notepad", ""), (None, "")])
def test_save_under_a_name_and_close(before, it):
    said = f"type hello and save {it}as fever note and close it" if before else "type hello in notepad and save it as fever note and close it"
    n, _, _ = _talk(*filter(None, [before, said, "yes", "yes", "yes", "yes"]))
    calls = [x for x in n.calls if x[0] != "open_app"]
    assert [x[0] for x in calls] == ["send_message", "save_file", "close_app"] and "save" not in str(calls[0]), n.calls
    assert "fever note" in str(calls[1]) and "close" not in str(calls[1])


@pytest.mark.parametrize("said", ["open notepad and type hello and save it and then open calculator", "open notepad and type hello and save it"])
def test_save_it_after_words_without_an_app_is_an_order_in_a_job_too(said):
    """It was typed into the note, and JARVIS said that every step was done."""
    n, _, _ = _talk(said, "yes", "yes", "yes", "yes")
    assert [x[0] for x in n.calls] == ["open_app", "send_message", "save_file"] and "save" not in str(n.calls[1]), n.calls


@pytest.mark.parametrize("said", ["type hello and save it in documents", "type hello and save to the desktop"])
def test_what_still_sounds_like_an_order_is_not_typed(said):
    n, _, spoken = _talk("open notepad", said, mode="auto")
    assert [x[0] for x in n.calls] == ["open_app"] and "Done." not in spoken[-1]


def test_words_before_open_calculator_are_not_dropped():
    """Also on main: only the calculator was opened, and JARVIS said "Done."."""
    n, c, spoken = _talk("type hello and open calculator", "yes", "yes")
    assert not c.calls and "Done." not in spoken
    n, c, _ = _talk("open notepad", "type hello and open calculator", "yes", "yes", "yes")
    assert "hello" in str(n.calls) and [x[0] for x in c.calls] == ["open_app"]


def test_without_paint_in_the_start_menu_nothing_is_cut(monkeypatch):
    from AgentCore import agent_loop
    monkeypatch.setattr(agent_loop, "_start_apps", lambda: [])
    assert followup.order("type hello and save it and close it and open paint", _last()) == ""


@pytest.mark.parametrize("said,doubt", [
    ("open notepad and type clean the wound and save it and close it", True), ("open notepad and type hello and save it in documents", True), ("open notepad and type hello and save as fever note and next patient", True),
    # "in notepad" shows where the words end, so one question less
    ("open notepad and type hello in notepad and save it as x and close it", False), ("open notepad and type hello in notepad and then close notepad", False), ("open notepad and type hello and save it", False),
    ("open notepad and type close it with sutures", False), ("open notepad and then open calculator", False),
])
def test_when_a_whole_job_is_asked_about_first(said, doubt):
    from AgentCore import agent_loop
    assert followup.in_doubt(said, agent_loop.split_steps(said), False) is doubt


def test_a_whole_job_with_words_that_sound_like_an_order_is_asked_about_in_auto():
    n, _, spoken = _talk("open notepad and type hello and save it in documents", "no", mode="auto")
    assert n.calls == [] and "save it in documents" in " ".join(spoken)


def test_a_whole_job_that_closes_what_it_wrote_is_asked_about_in_auto():
    n, _, _ = _talk("open notepad and type clean the wound and save it and close it", "no", mode="auto")
    assert n.calls == []


def test_a_note_that_may_end_in_close_it_is_asked_about_even_in_auto():
    """"Clean the wound and then close it": the wound, or Notepad?"""
    n, _, spoken = _talk("open notepad", "type clean the wound and then close it", "no", mode="auto")
    assert [x[0] for x in n.calls] == ["open_app"] and any("close notepad" in t.lower() for t in spoken)
