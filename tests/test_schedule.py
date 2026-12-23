"""Opening apps at a set time: only opening, only on time, once, and it can be seen and undone."""
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest import mock

import pytest

from AgentCore.intent_router import IntentRouter
from AgentCore.skills import NormalizingRegistry, schedule

WED = datetime(2026, 12, 23, 8, 0)


@pytest.fixture
def w():
    w = SimpleNamespace(now=WED)
    reg = NormalizingRegistry(schedule.make_skills(clock=lambda: w.now))
    w.say = lambda t: reg.run(t)
    return w


def test_the_whole_way(w):
    assert w.say("open whatsapp every day at nine a m").text.startswith("Okay, I'll open whatsapp every day at 9:00 AM.")
    assert w.say("open notepad at 10:30 am").text.startswith("Okay, I'll open notepad at 10:30 AM today.")
    assert w.say("what is scheduled").text == "Scheduled: open whatsapp every day at 9:00 AM; open notepad at 10:30 AM today."
    assert schedule.take_due(WED) == []
    due = schedule.take_due(WED + timedelta(hours=1, seconds=10))
    assert [(i["app"], i["adapter"], i["late"]) for i in due] == [("whatsapp", "whatsapp_desktop", False)]
    assert schedule.take_due(WED + timedelta(hours=1, minutes=1)) == []  # once
    assert [i["app"] for i in schedule.take_due(WED + timedelta(hours=2, minutes=31))] == ["notepad"]
    assert [i["app"] for i in schedule.load()] == ["whatsapp"]
    assert "Cancelled: open whatsapp" in w.say("cancel the schedule for whatsapp").text and w.say("what is scheduled").text == "Nothing is scheduled."


def test_a_missed_time_is_not_done_late_and_the_next_one_is_right(w):
    w.say("open whatsapp every day at 9 am")
    due = schedule.take_due(WED + timedelta(days=3, hours=5))
    assert len(due) == 1 and due[0]["late"] is True
    assert schedule.load()[0]["next"] == "2026-12-27T09:00"


@pytest.mark.parametrize("said,first,second", [("open whatsapp every weekday at 7 am", "2026-12-24T07:00", "2026-12-25T07:00"), ("open whatsapp every monday at 9 am", "2026-12-28T09:00", "2027-01-04T09:00"),
                                               ("open whatsapp at 7 am on weekdays", "2026-12-24T07:00", "2026-12-25T07:00"), ("open whatsapp every sunday at 9 am", "2026-12-27T09:00", "2027-01-03T09:00")])
def test_days(w, said, first, second):
    assert w.say(said).ok and schedule.load()[0]["next"] == first
    schedule.take_due(datetime.fromisoformat(first))
    assert schedule.load()[0]["next"] == second


def test_weekdays_skip_the_weekend(w):
    w.now = datetime(2026, 12, 25, 20, 0)  # Friday evening
    w.say("open whatsapp every weekday at 9 am")
    assert schedule.load()[0]["next"] == "2026-12-28T09:00"


@pytest.mark.parametrize("said", ["send good morning to mom on whatsapp every day at 9 am", "close chrome every day at 9 pm",
                                  "play lofi on youtube daily at 6 am", "delete old files every monday at 9 am"])
def test_only_opening_can_be_planned(w, said):
    got = w.say(said)
    assert not got.ok and "only open an app" in got.text and schedule.load() == []
    assert IntentRouter().classify(said).extracted_entities.get("skill") == "schedule_refused"


@pytest.mark.parametrize("said", ["open the garage at 9 am", "open notepad at nine"])
def test_what_isnt_clear_is_not_planned(w, said):
    assert not w.say(said).ok and schedule.load() == []


@pytest.mark.parametrize("said,skill", [("remind me to open whatsapp at 9 am", "reminders"), ("open whatsapp", None), ("open notepad and type at 9 am", None), ("type meet me every day in notepad", None),
                                        ("write take one tablet every day in notepad", None), ("open whatsapp every day at 9 am", "schedule_add"),
                                        ("type in notepad take one tablet every day", None), ("in notepad type take one tablet every day at 9 am", None), ("make a note in notepad to walk every day", None),
                                        ("message mom saying take the tablet every day at 9 am", None), ("add a note for this patient take one tablet every day", "opd_note"),
                                        ("note for this patient open the wound every day", "opd_note"), ("tell mom that i walk every day", None)])
def test_it_does_not_take_other_sentences(said, skill):
    with mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        assert IntentRouter().classify(said).extracted_entities.get("skill") == skill


@pytest.mark.parametrize("text", ["{", "[1, 2]", '[{"app": "x"}]', '{"a": 1}', '[{"app": "x", "adapter": "y", "next": "soon", "days": ""}]'])
def test_a_broken_file_opens_nothing(text):
    schedule._file().write_text(text)
    assert schedule.load() == [] and schedule.take_due(WED) == []


def _service():
    import jarvis
    s = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    s._speak, s._odav = mock.Mock(), mock.Mock()
    s._odav.run_intent.return_value = SimpleNamespace(message="WhatsApp is open.")
    return s


def test_jarvis_opens_it_and_says_so(w):
    s = _service()
    item = {"app": "whatsapp", "adapter": "whatsapp_desktop", "next": "", "days": ""}
    with mock.patch.object(schedule, "take_due", return_value=[{**item, "late": False}, {**item, "app": "chrome", "late": True}]) as due:
        s._open_what_is_due()
        s._open_what_is_due()  # looks only every 15 seconds
    assert due.call_count == 1 and s._odav.run_intent.call_count == 1
    sent = s._odav.run_intent.call_args.args[0]
    assert (sent.adapter, sent.action, sent.message) == ("whatsapp_desktop", "open_app", "")
    assert [c.args[0] for c in s._speak.call_args_list] == ["As planned: WhatsApp is open.", "I didn't open chrome at its time, because I wasn't running or was busy."]


def test_nothing_is_opened_if_it_cannot_be_written_down():
    s = _service()
    with mock.patch.object(schedule, "take_due", side_effect=OSError("disk full")):
        s._open_what_is_due()
    s._odav.run_intent.assert_not_called()


@pytest.mark.parametrize("said,when", [("open whatsapp at 9 am tomorrow", "2026-12-24T09:00"), ("open whatsapp tomorrow at 7 am", "2026-12-24T07:00"),
                                       ("open whatsapp today at 9 am", "2026-12-23T09:00"), ("open whatsapp at 7 am", "2026-12-24T07:00"), ("open whatsapp today at 7 am", None)])
def test_today_and_tomorrow(w, said, when):  # it used to open at once
    got = w.say(said)
    assert ([i["next"] for i in schedule.load()] == [when] and got.ok) if when else ("already passed" in got.text and schedule.load() == [])


# ---------------------------------------------------------------- review of 9de7fa2e

@pytest.mark.parametrize("said", ["search google for sepsis news today", "read my whatsapp messages from today", "search youtube for ipl highlights today", "search google for exercises to do every day",
                                  "play a song for every monday on youtube", "read my gmail every day", "search google for buses at 9 am tomorrow", "send mom are you free tomorrow on whatsapp"])
def test_searches_and_messages_about_days_are_left_alone(said):  # B1
    assert "schedule" not in str(IntentRouter().classify(said).extracted_entities.get("skill"))


@pytest.mark.parametrize("said,when,days", [  # F1; "now" is Wednesday 23 December, 8 am
    ("open whatsapp on monday at 9 am", "2026-12-28T09:00", ""), ("open whatsapp at 9 am on wednesday", "2026-12-23T09:00", ""), ("open whatsapp on mondays at 9 am", "2026-12-28T09:00", "0"),
    ("open whatsapp on mondays and thursdays at 9 am", "2026-12-24T09:00", "03"), ("open whatsapp tonight at 9 pm", "2026-12-23T21:00", ""), ("open whatsapp tonight at 12 am", "2026-12-24T00:00", ""),
    ("open whatsapp at noon", "2026-12-23T12:00", ""), ("open whatsapp every day at midnight", "2026-12-24T00:00", "0123456"), ("open whatsapp in half an hour", "2026-12-23T08:30", ""),
    ("open whatsapp every morning at 9 am", "2026-12-23T09:00", "0123456"), ("open whatsapp every monday and friday at 9 am", "2026-12-25T09:00", "04"),
    ("open whatsapp every evening at seven thirty p m", "2026-12-23T19:30", "0123456"), ("open whatsapp on weekends at 9 am", "2026-12-26T09:00", "56"),
    ("open whatsapp tomorrow morning at 9 am", "2026-12-24T09:00", ""), ("open whatsapp in 10 minutes", "2026-12-23T08:10", ""), ("open my whatsapp daily at 9 am", "2026-12-23T09:00", "0123456"),
    ("open whatsapp every day at 9 am please", "2026-12-23T09:00", "0123456"), ("open whatsapp tonight at midnight", "2026-12-24T00:00", ""),
])
def test_the_right_day(w, said, when, days):
    got = w.say(said)
    assert got.ok and [(i["next"], i["days"], i["app"]) for i in schedule.load()] == [(when, days, "whatsapp")], got.text


@pytest.mark.parametrize("said", ["open whatsapp on 25 december at 9 am", "open whatsapp day after tomorrow at 9 am", "open whatsapp every day", "open whatsapp tomorrow", "open whatsapp next thursday at 9 am", "open whatsapp tonight at 9 am", "open whatsapp every other day at 9 am",
                                  "open whatsapp every month at 9 am", "open whatsapp every day in 10 minutes", "open whatsapp at 9 am for the ward round", "open whatsapp at 9 am or 10 am", "open whatsapp on monday",
                                  "open whatsapp every day please", "open whatsapp tonight", "open whatsapp this evening please", "open whatsapp today at midnight"])
def test_a_day_it_does_not_understand_is_asked_about(w, said):
    """Neither opened now nor planned for a guessed day."""
    assert IntentRouter().classify(said).extracted_entities.get("skill") == "schedule_add"
    got = w.say(said)
    assert not got.ok and schedule.load() == [] and ("not sure" in got.text)


@pytest.mark.parametrize("said", ["open tomorrow's list in notepad", "open the monday report", "open the daily report in notepad", "open the daily news in chrome", "open the note on monday meeting in notepad", "open notepad", "open chrome and search for buses at 9 am", "start the practice queue"])
def test_other_openings_are_left_alone(said):
    assert "schedule" not in str(IntentRouter().classify(said).extracted_entities.get("skill"))


def test_the_same_plan_twice_is_one_plan(w):  # F6
    w.say("open whatsapp every day at 9 am")
    assert "already planned" in w.say("open my whatsapp daily at 9 am").text and len(schedule.load()) == 1


@pytest.mark.parametrize("bad", [{"days": "someday"}, {"next": "2026-12-23T09:00+05:30"}, {"next": "2026-13-45T09:00"}, {"days": "0123456789"}, {"adapter": 5}])
def test_an_edited_plan_stops_nothing(w, bad):  # F4
    import json
    item = {"app": "whatsapp", "adapter": "whatsapp_desktop", "next": "2026-12-23T09:00", "days": ""}
    schedule._file().write_text(json.dumps([{**item, **bad}]))
    assert schedule.take_due(datetime(2026, 12, 23, 9, 1)) == [] and w.say("what is scheduled").text == "Nothing is scheduled."
    s = _service()
    with mock.patch.object(schedule, "take_due", side_effect=TypeError("x")):
        s._open_what_is_due()
    s._odav.run_intent.assert_not_called()


def test_it_waits_while_someone_is_typing():  # F5
    s = _service()
    with mock.patch("platform_adapters.verify.idle_seconds", return_value=3.0), mock.patch.object(schedule, "take_due") as due:
        s._open_what_is_due()
    due.assert_not_called()


def test_the_record_says_it_was_a_plan():  # F2
    from AgentCore import audit_trail
    s = _service()
    s._odav.run_intent.side_effect = lambda i: audit_trail.emit_clinical_action(what_adapter=i.adapter, what_action=i.action, what_target=i.target, why=i.source_text) and SimpleNamespace(message="ok")
    with mock.patch.object(schedule, "take_due", return_value=[{"app": "whatsapp", "adapter": "whatsapp_desktop", "next": "", "days": "", "late": False}]):
        s._open_what_is_due()
    e = audit_trail.get_clinical_audit_log().get_entries()[-1]
    assert (e["source"], e["why"], e["consent"]) == ("schedule", "asked by: schedule", "planned_by_the_user_earlier")
