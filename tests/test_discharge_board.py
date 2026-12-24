"""The practice discharge board: what is missing, whose it is, since when; and what JARVIS must not do with it."""
import json
import re
from datetime import datetime, timedelta

import pytest

from AgentCore.agent_loop import _READ_ONLY_SKILLS, split_steps
from AgentCore.hospital import discharge_board as board_mod
from AgentCore.hospital import discharge_screen, opd_screen
from AgentCore.hospital.discharge_board import DischargeBoard
from AgentCore.intent_router import IntentRouter
from AgentCore.skills import NormalizingRegistry, discharge_board


class Ward:
    """The practice board with a clock that can be moved."""

    def __init__(self):
        self.now = datetime(2026, 12, 23, 9, 0)
        self.reg = NormalizingRegistry(discharge_board.make_skills(clock=lambda: self.now))
        self("start the practice discharge board")

    def __call__(self, *texts, after=0):
        self.now += timedelta(minutes=after)
        for t in texts:
            self.last = self.reg.run(t)
        return self.last.text

    def board(self):
        return DischargeBoard(clock=lambda: self.now)

    def bed(self, n):
        return next(b for b in self.board().view() if b["bed"] == n)

    def state(self, n):
        return {s["id"]: s["state"] for s in self.bed(n)["steps"]}

    def events(self):
        return self.board().log.events()


@pytest.fixture
def ward():
    return Ward()


TO_THE_DOOR = ("the summary for bed {n} is ready", "the medicines for bed {n} are given", "the final bill for bed {n} is done", "bed {n} has paid", "the papers for bed {n} are given")


def test_the_doctors_word_opens_the_first_steps_and_later_ones_wait(ward):
    assert ward("the doctor says bed four can go home") == "Written down: the doctor says bed 4 can go home. Next: doctor, the summary and pharmacy, the medicines."
    assert ward.state(4) == {"may_go": "said", "summary": "open", "medicines": "open", "bill": "waits", "insurer": "waits", "payment": "waits", "papers": "waits", "left": "waits", "clean": "waits"}
    assert ward("what is holding bed 4", after=50) == ("Bed 4 is waiting for the summary (doctor, for 50 minutes) and the medicines (pharmacy, for 50 minutes, late). 5 more steps come after that.")


def test_a_patient_who_pays_has_no_insurer_step(ward):
    ward("bed 5 can go home")
    assert "insurer" not in ward.state(5)
    assert "not needed" in ward("the approval for bed 5 is received") and not ward.last.ok
    for t in TO_THE_DOOR:
        ward(t.format(n=5), after=5)
    assert ward("what is holding bed 5") == "Nothing is holding bed 5. Every step before leaving is done."
    assert ward("who can leave now") == "Ready to leave: bed 5."


def test_said_and_confirmed_are_not_the_same(ward):
    ward("bed 4 can go home", "the pharmacy says the medicines for bed 4 are given")
    assert ward.state(4)["medicines"] == "said"
    assert "somebody else has to confirm" in ward("the pharmacy confirms the medicines for bed 4") and ward.state(4)["medicines"] == "said"
    assert ward("the family confirms the medicines for bed 4") == "The medicines for bed 4: written down that the family confirms it." and ward.state(4)["medicines"] == "confirmed"
    ward("undo the last discharge change")
    assert ward.state(4)["medicines"] == "said"


def test_somebody_elses_word_alone_marks_nothing(ward):
    ward("bed 4 can go home")
    assert "nothing to confirm" in ward("the family says the medicines for bed 4 are given") and ward.state(4)["medicines"] == "open"


def test_when_the_family_says_no_the_step_is_open_again(ward):
    ward("bed 4 can go home", "the medicines for bed 4 are given")
    ward.now += timedelta(minutes=10)
    assert ward("the family says the medicines for bed 4 are not given") == ("It was called done at 9 AM, but the family says no. The medicines for bed 4 are open again. Next: pharmacy, the medicines.")
    assert ward("what is waiting for the pharmacy") == "Waiting for the pharmacy: bed 4, the medicines, for less than a minute."
    assert [e["by"] for e in ward.events() if e["what"] == "reopened"] == ["family"]


def test_the_insurers_three_hours_count_from_asking(ward):
    ward("bed 2 can go home", "the summary for bed 2 is ready", "the medicines for bed 2 are given", "the final bill for bed 2 is ready")
    assert "not asked yet, for 4 hours" in ward("what is holding bed 2", after=240) and "late" not in ward.last.text
    assert ward("asked the insurer for bed 2") == "Written down: the insurer was asked for bed 2. They have 3 hours."
    assert ward("which discharges are late", after=179) == "Nothing is late."
    assert ward("which discharges are late", after=2) == "Late: bed 2, the insurer's approval (insurance desk, asked 3 hours 1 minute ago)."
    assert ward("the insurer approved bed 2").endswith("Next: billing, the payment.")
    assert "no insurer to ask" in ward("asked the insurer for bed 1")


def test_leaving_with_something_open_needs_a_yes(ward):
    ward("bed 5 can go home", "the summary for bed 5 is ready")
    before = len(ward.events())
    text = ward("bed 5 has left")
    assert text == "Still open for bed 5: the medicines, the final bill, the payment and the papers. Write down that the patient has left anyway? Say yes or no."
    assert len(ward.events()) == before and ward.bed(5)["state"] == "held"
    ward.last.confirm()
    assert ward.bed(5)["state"] == "left"


def test_the_doctor_can_stop_a_discharge_and_what_was_done_stays(ward):
    ward("bed 4 can go home", "the summary for bed 4 is ready")
    assert ward("bed 4 can't go home") == "The discharge of bed 4 is stopped. What was done stays written down."
    assert ward.bed(4)["state"] == "in" and ward("what is holding bed 4") == "The doctor hasn't said that bed 4 can go home. Ready already: the summary."
    assert ward("what is waiting for the pharmacy") == "Nothing is waiting for the pharmacy."


def test_work_done_early_is_kept_and_says_what_is_open_before_it(ward):
    assert ward("the summary for bed 6 is ready") == "Written down: the summary for bed 6, done. Still open before it: the doctor's word."
    assert ward("bed 6 can go home").endswith("Next: pharmacy, the medicines.")


def test_a_step_done_early_opens_nothing_until_all_before_it_is_done(ward):
    """Review of 71a3a6b5: after "the papers are given" JARVIS sent the nurse to see the
    patient off, with summary, medicines, bill and payment still open."""
    ward("bed 5 can go home")
    assert "Next" not in ward("the papers for bed 5 are given") and ward.state(5)["left"] == "waits" and "leaving" not in ward("what is waiting for the nurse")
    assert "Next" not in ward("the bill for bed 5 is ready") and ward.state(5)["payment"] == "waits"
    ward("the summary for bed 5 is ready", after=10)
    assert ward("the medicines for bed 5 are given", after=10) == "Written down: the medicines for bed 5, done. Next: billing, the payment."
    assert ward("bed 5 has paid", after=5) == "Written down: the payment for bed 5, done. Next: nurse, leaving the ward."
    assert ward("what is waiting for the nurse", after=3) == "Waiting for the nurse: bed 5, leaving the ward, for 3 minutes."


def test_a_bed_is_clean_only_after_the_patient_left(ward):
    ward("bed 5 can go home")
    assert "hasn't left yet" in ward("bed 5 is clean") and not ward.last.ok
    ward("bed 5 has left")
    ward.last.confirm()
    assert ward.bed(5)["state"] == "left" and "cleaning the bed" in ward("what is waiting for housekeeping")
    ward("bed 5 is clean")
    assert ward.bed(5)["state"] == "empty"


@pytest.mark.parametrize("said", ["the medicines for bed 5 are ready", "the medicines for bed 5 are here", "the summary for bed 5 is paid", "the papers for bed 5 are ready", "the pharmacy says the medicines for bed 5 are in"])
def test_ready_is_not_given(ward, said):
    ward("bed 5 can go home")
    before = len(ward.events())
    assert "I changed nothing. Say it like" in ward(said) and len(ward.events()) == before


def test_not_ready_is_not_given_either(ward):
    ward("bed 5 can go home", "the medicines for bed 5 are given")
    assert "are open again" in ward("the family says the medicines for bed 5 are not ready") and ward.state(5)["medicines"] == "open"


def test_not_paid_says_nothing_about_the_medicines(ward):
    ward("bed 5 can go home", "the medicines for bed 5 are given")
    assert "are not given'" in ward("the medicines for bed 5 are not paid")
    assert ward.state(5)["medicines"] == "said"


def test_a_paid_bill_is_the_payment(ward):
    ward("bed 5 can go home", "the summary for bed 5 is ready", "the medicines for bed 5 are given", "the final bill for bed 5 is ready")
    assert ward("the bill for bed 5 is paid").startswith("Written down: the payment for bed 5, done.")


def test_nobody_named_a_doctor(ward):
    assert ward("discharge bed 3").startswith("Written down as the doctor's decision: bed 3 can go home. If it isn't, say 'undo the last discharge change'.")
    ward("the doctor says bed 2 can go home")
    assert [e["doctor_named"] for e in ward.events() if e["what"] == "done"] == [False, True]
    assert not str(IntentRouter().classify("the nurse says bed 2 can go home").extracted_entities.get("skill") or "").startswith("board_")


def test_numbers_come_from_the_events_and_name_no_person(ward):
    assert "Nobody on the board has left yet" in ward("how long do discharges take")
    ward("bed 5 can go home")
    for t, wait in zip(TO_THE_DOOR, (30, 60, 10, 5, 5)):
        ward(t.format(n=5), after=wait)
    ward("bed 5 has left", after=10)
    assert ward("how long do discharges take") == "1 patient has left. From the doctor's word to leaving took 2 hours. The slowest step was the medicines, 1 hour 30 minutes."


@pytest.mark.parametrize("said,why", [("bed 40 can go home", "no bed 40"), ("the medicines for bed 4 are not given", "not marked as done"), ("bed 4 can't go home", "nothing to stop"), ("undo the last discharge change", "nothing to undo")])
def test_what_makes_no_sense_changes_nothing(ward, said, why):
    assert why in ward(said) and not ward.last.ok and len(ward.events()) == 1


def test_the_same_thing_twice_is_written_once(ward):
    ward("bed 4 can go home")
    ward("bed 4 can go home", after=5)
    assert "already done at 9 AM" in ward.last.text and len(ward.events()) == 2


def test_starting_again_asks_while_someone_is_still_to_leave(ward):
    ward("bed 4 can go home")
    assert "1 patient still to leave" in ward("start a new discharge board") and ward.last.confirm
    ward.last.confirm()
    assert ward.bed(4)["state"] == "in"


def test_without_a_board_every_question_says_so():
    reg = NormalizingRegistry(discharge_board.make_skills())
    for t in ("what is holding bed 4", "what is waiting for the pharmacy", "who can leave now", "what has waited longest", "which discharges are late", "how long do discharges take", "bed 4 can go home", "undo the last discharge change", "show the discharge board"):
        assert reg.run(t).text == board_mod.NO_BOARD, t


def test_a_changed_record_is_not_used(ward):
    ward("bed 4 can go home")
    path = ward.board().log.path
    path.write_text(path.read_text().replace('"bed":4', '"bed":5'))
    assert "changed outside JARVIS" in ward("what is holding bed 4") and not ward.last.ok
    assert "Put it aside" in ward("start the practice discharge board")
    ward.last.confirm()
    assert ward("who can leave now") == "Nobody is ready to leave."


@pytest.mark.parametrize("text", ["the summary of the meeting is ready", "bed 4 is broken", "what is waiting for me", "who can come today", "the bill for the hotel is paid", "check the discharge summary for asha devi", "make a note bed 4 can go home",
                                  "type the summary for bed 4 is ready in notepad", "send bed 4 can go home to ravi on whatsapp", "note for this patient bed 4 has left", "remind me to say bed 4 can go home at 5 pm", "is bed 4 fit to go home", "should bed 4 go home",
                                  "bed 4 can go home if the fever is gone", "the medicines for bed 4 are given twice a day", "how long does surgery take"])
def test_other_sentences_never_reach_the_board(text):
    assert not str(IntentRouter().classify(text).extracted_entities.get("skill") or "").startswith("board_")


def test_the_step_file_is_the_hospitals_to_change(tmp_path):
    f = tmp_path / "steps.yaml"
    f.write_text("- {id: may_go, name: the doctor's word, who: doctor}\n- {id: scan, name: the last scan, who: radiology, after: [may_go], minutes: 10}\n- {id: left, name: leaving, who: nurse, after: [scan]}\n")
    b = DischargeBoard(steps=board_mod.read_steps(f))
    b.start(), b.done(4, "may_go")
    assert "the last scan (radiology" in b.held(4)
    for wrong, why in (("- {id: left, name: x, who: y}\n", "the first step must be"), ("- {id: may_go, name: x, who: y}\n- {id: left, name: x, who: y, after: [scan]}\n", "must stand above it")):
        f.write_text(wrong)
        with pytest.raises(ValueError, match=why):
            board_mod.read_steps(f)


def test_questions_are_read_only_and_changes_are_not():
    skills = {s.name: s for s in discharge_board.make_skills()}
    for name, s in skills.items():
        assert s.changes_state != (name in _READ_ONLY_SKILLS), name


def test_a_plan_can_use_the_board():
    assert split_steps("start the practice discharge board and then show the discharge board") == ["start the practice discharge board", "show the discharge board"]


def test_the_page_gets_the_beds_and_shares_nothing_with_the_other_list(ward, tmp_path):
    ward("bed 4 can go home")
    b = ward.board()
    discharge_screen.write(b.log.events(), b.view(), tmp_path)
    data = json.loads(re.fullmatch(r"show\((.*)\);\n", (tmp_path / "list.js").read_text(), re.S).group(1))
    assert data["step"] == 2 and [x["bed"] for x in data["beds"] if x["state"] == "held"] == [4]
    page = discharge_screen.PAGE.read_text(encoding="utf-8")
    assert discharge_screen.TITLE in page and "invented" in page and "innerHTML" not in page and "http" not in page.replace('http-equiv', '')
    assert discharge_screen.PAGE_NAME != opd_screen.PAGE_NAME and board_mod.folder() != b.log.path.parent.parent


def test_the_screen_is_checked_not_assumed(ward, monkeypatch):
    titles = []
    monkeypatch.setattr("platform_adapters.verify.window_titles", lambda: titles)
    monkeypatch.setattr(discharge_screen, "open_window", lambda where: titles.append("x") or True)
    monkeypatch.setattr(discharge_screen, "shows", lambda step, timeout=0: False)
    assert "can't see it" in ward("show the discharge board") and not ward.last.ok


@pytest.mark.parametrize("said,steps", [
    ("bed 4 can go home and bed 5 can go home", ["bed 4 can go home", "bed 5 can go home"]), ("bed 4 and bed 5 can go home", ["bed 4 can go home", "bed 5 can go home"]),
    ("the doctor says beds 4, 5 and six can go home", ["the doctor says bed 4 can go home", "the doctor says bed 5 can go home", "the doctor says bed six can go home"]),
    ("beds 4 and 5 have paid", ["bed 4 has paid", "bed 5 has paid"]), ("beds 4 and 5 are clean", ["bed 4 is clean", "bed 5 is clean"]),
    ("the doctor says bed 4 can go home and bed 5 can go home", ["the doctor says bed 4 can go home", "the doctor says bed 5 can go home"]), ("what is holding bed 4 and who can leave now", ["what is holding bed 4", "who can leave now"]),
    ("the summary for bed 4 is ready and the medicines for bed 4 are given", ["the summary for bed 4 is ready", "the medicines for bed 4 are given"]),
])
def test_orders_for_several_beds(said, steps):
    assert split_steps(said) == steps


@pytest.mark.parametrize("said", ["bed and breakfast can be booked", "note for this patient bed 4 and bed 5 can go home", "type bed 4 and bed 5 can go home", "beds 4 and 5 are near the window", "remind me that bed 4 and bed 5 can go home"])
def test_other_words_about_beds_are_not_cut(said):
    assert split_steps(said) == [said]


def test_an_already_does_not_stop_the_other_beds():
    from tests.test_agent_supervised import _talk
    _, _, spoken = _talk("start the practice discharge board", "bed 4 can go home", "beds 4 and 5 can go home", "yes", "yes", "yes", "what is holding bed 4 and who can leave now", "yes")
    assert "Step 1: The doctor's word for bed 4: already done" in " ".join(spoken) and "All 2 steps are done" in " ".join(spoken)
    assert "Still waiting for something: beds 4 and 5." in " ".join(spoken)


# -- the timeline of one stay ------------------------------------------------------

def test_what_happened_with_a_bed_in_order_and_what_it_waits_for_now(ward):
    ward("the doctor says bed 4 can go home")
    ward("the medicines for bed 4 are given", after=20)
    ward("the family says the medicines for bed 4 are not given", after=10)
    ward("the summary for bed 4 is ready", "the medicines for bed 4 are given", after=15)
    ward("the family confirms the medicines for bed 4", after=1)
    assert ward("what happened with bed 4").startswith(
        "The discharge of bed 4: at 9 AM the doctor said that the patient can go home; at 9:20 AM the medicines were called done; at 9:30 AM the family said that the medicines are not done; "
        "at 9:45 AM the summary was called done; the medicines were called done; at 9:46 AM the family confirmed the medicines. Now: Bed 4 is waiting for the final bill (billing, for 1 minute)."), ward.last.text


def test_what_was_undone_and_other_beds_are_not_in_it(ward):
    ward("bed 4 can go home", "bed 7 can go home", "the summary for bed 4 is ready", "undo the last discharge change")
    said = ward("show me the timeline of bed 4")
    assert said.startswith("The discharge of bed 4: at 9 AM the patient was called ready to go home, no doctor named. Now: ") and "summary was" not in said


def test_nothing_yet_no_such_bed_no_board(ward):
    assert ward("what happened with bed 4") == "Nothing is written down for the discharge of bed 4 yet. The doctor hasn't said that bed 4 can go home."
    assert ward("bed 99's timeline") == "There is no bed 99 on the board."


def test_a_long_story_says_that_it_is_not_the_whole(ward):
    ward("bed 4 can go home")
    for _ in range(5):
        ward("the summary for bed 4 is ready", "the doctor says the summary for bed 4 is not ready", after=1)
    said = ward("tell me the discharge history of bed 4")
    assert said.startswith("The discharge of bed 4, the last 8 of 11 entries: ") and said.count("the summary was called done") == 4 and said.count("the summary is not done") == 4


def test_the_hospitals_entry_stands_where_it_happened_and_is_named(ward):
    from AgentCore.hospital.hospital_facts import Seen
    ward("bed 4 can go home", after=60)
    at = ward.now.timestamp()
    ward("the summary for bed 4 is ready", after=10)
    ward.board().heard_from_the_system({4: [Seen("medicines", True, at + 300, first=at + 300)]})
    ward.now += timedelta(minutes=5)
    ward.board().heard_from_the_system({4: []})
    assert "at 10:05 AM the medicines were entered as done in the hospital's system; at 10:10 AM the summary was called done; at 10:15 AM the entry for the medicines was gone from the hospital's system." in ward("what has happened with bed 4")


@pytest.mark.parametrize("text", ["what is the history of bed 4", "tell me the history of the patient in bed 4", "bed 4's history", "what happened to the patient", "what happened yesterday"])
def test_the_medical_history_is_not_the_discharge(text):
    assert (IntentRouter().classify(text).extracted_entities or {}).get("skill") != "board_story"


@pytest.mark.parametrize("text", ["what happened with bed four", "what has happened with bed 4 so far?", "show me the timeline of bed 4", "what's the discharge history of the patient in bed 4", "bed 4's timeline"])
def test_the_timeline_is_asked_for_in_many_ways(text):
    assert IntentRouter().classify(text).extracted_entities["skill"] == "board_story"


def test_what_was_only_told_never_sounds_like_a_fact(ward):
    ward("the doctor says bed 4 can go home", "bed 4 is a private patient", "bed 4 has left")
    ward.reg.run("bed 4 has left").confirm()
    said = ward("what happened with bed 4")
    assert "written down that the patient pays without an insurer" in said and "it was written down that the patient left" in said, said


def test_the_hospitals_entry_is_told_once_and_as_it_stands(ward):
    from AgentCore.hospital.hospital_facts import Seen
    ward("bed 4 can go home", after=60)
    now = ward.now.timestamp()
    ward.board().heard_from_the_system({4: [Seen("medicines", True, now - 600, first=now - 600)]})
    ward.board().heard_from_the_system({4: [Seen("medicines", True, now - 300, first=now - 300)]})  # corrected there
    ward.board().heard_from_the_system({4: [Seen("medicines", True, now - 300, first=now - 300), Seen("summary", True, now + 2700, first=now + 2700)]})
    said = ward("what happened with bed 4")
    assert said.count("the medicines are entered as done in") == 1 and "at 9:55 AM the medicines" in said
    assert "at 10:45 AM the summary is entered as done for that time, which is still to come, in the hospital's system" in said, said


def test_an_entry_that_is_no_longer_done_is_told_with_its_reason(ward):
    from AgentCore.hospital.hospital_facts import Seen
    ward("bed 4 can go home", after=60)
    now = ward.now.timestamp()
    ward.board().heard_from_the_system({4: [Seen("summary", True, now - 600, first=now - 600)]})
    ward.now += timedelta(minutes=5)
    ward.board().heard_from_the_system({4: [Seen("summary", False, why="it is only a draft")]})
    said = ward("what happened with bed 4")
    assert "at 9:50 AM the summary was entered as done in the hospital's system; " in said and "; at 10:05 AM the hospital's system no longer had the summary as done, it is only a draft." in said, said


def test_an_entry_that_comes_and_goes(ward):
    from AgentCore.hospital.hospital_facts import Seen
    ward("bed 4 can go home", after=60)
    now, there = ward.now.timestamp(), ward.board().heard_from_the_system
    for _ in range(2):
        there({4: [Seen("medicines", True, now - 600, first=now - 600)]})
        ward.now += timedelta(minutes=5)
        ward.board().heard_from_the_system({4: []})
    ward.board().heard_from_the_system({4: [Seen("summary", True, now + 7200, first=now + 7200)]})
    ward.board().heard_from_the_system({4: [Seen("summary", False, why="it is only a draft")]})
    said = ward("what happened with bed 4")
    assert said.count("the medicines were entered as done") == 1 and said.count("the entry for the medicines was gone") == 2 and "still to come" not in said, said
