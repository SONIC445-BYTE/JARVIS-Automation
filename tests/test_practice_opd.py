"""The practice OPD list: every change is an event, can be undone, and is what is said."""
import json
import re
import threading

import pytest

from AgentCore.event_log import Damaged, EventLog
from AgentCore.hospital import opd_queue, opd_screen
from AgentCore.hospital.opd_queue import OpdQueue
from AgentCore.intent_router import IntentRouter
from AgentCore.skills import NormalizingRegistry, opd


@pytest.fixture
def q():
    return OpdQueue()


@pytest.fixture
def say():
    reg = NormalizingRegistry(opd.make_skills())
    return lambda text: reg.run(text)


def states(q):
    return {p["token"]: p["state"] for p in q.patients()}


def test_a_morning_in_the_opd(q, say):
    assert say("next patient").text == opd_queue.NO_LIST and not q.log.path.exists()
    assert "8 invented patients" in say("start the practice queue").text
    assert say("next patient").text == "Token 1, please. 7 waiting."
    assert say("note for this patient, fever for seven days, b p one sixty by ninety").text == "Noted for token 1: fever for seven days, b p one sixty by ninety"
    assert say("call the next patient").text == "Token 2, please. Token 1 is done. 6 waiting."
    assert say("this patient is not here").text == "Token 2 is marked not here."
    assert say("next patient").text == "Token 3, please. 5 waiting; 1 not here."
    assert "haven't ordered anything" in say("send this patient for tests").text
    assert say("token two is back").text == "Token 2 is waiting again."
    assert say("who is next").text == "Nobody is with you. Token 2 is next. 6 waiting; 1 at tests."
    assert say("next patient").text.startswith("Token 2, please.")
    assert say("done with this patient").text == "Token 2 is done."
    assert states(q) == {1: "done", 2: "done", 3: "tests", 4: "waiting", 5: "waiting", 6: "waiting", 7: "waiting", 8: "waiting"}
    assert q.patients()[0]["notes"] == ["fever for seven days, b p one sixty by ninety"]


def test_undo_goes_back_one_step_at_a_time_and_deletes_nothing(q):
    q.start(3)
    for _ in range(3):
        q.next()
    q.note("cough", None)
    before = len(q.log.events())
    assert "note for token 3" in q.undo()[0]
    assert q.undo()[0] == "Undone: token 2 is with you again, token 3 is waiting again."
    assert states(q) == {1: "done", 2: "with_doctor", 3: "waiting"}
    q.undo(), q.undo()
    assert set(states(q).values()) == {"waiting"} and q.undo() == ("There is nothing to undo.", False)
    assert len(q.log.events()) == before + 4


def test_what_can_not_be_done_changes_nothing(q):
    q.start(3)
    q.next()
    n = len(q.log.events())
    for run in (lambda: q.call(2), lambda: q.call(1), lambda: q.call(9), lambda: q.move("back", "waiting", 1, ""), lambda: q.move("done", "done", 2, ""),
                lambda: q.move("away", "away", 9, ""), lambda: q.note("x", 9)):
        text, changed = run()
        assert not changed and text
    assert len(q.log.events()) == n
    q.next(), q.next(), q.next()
    assert q.next() == ("There is no next patient. Nobody is waiting.", False)


def test_every_change_says_who_when_what_why_source_and_consent(q):
    q.start(3), q.next(), q.note("cough", None), q.undo()
    for e in q.log.events():
        assert e["who"] and e["ts"] and e["what"] and e["why"] and e["source"] == "voice" and e["consent"] and e["list"] == "practice_opd"


def test_starting_again_asks_first(say, q):
    say("start the practice queue"), say("next patient")
    got = say("start the practice queue")
    assert "8 patients not finished" in got.text and got.confirm and states(q)[1] == "with_doctor"
    assert "8 invented" in got.confirm().text and states(q)[1] == "waiting"


@pytest.mark.parametrize("damage", [
    lambda lines: [lines[0], lines[1].replace(b'"done"', b'"away"').replace(b"moved", b"noted")] + lines[2:],
    lambda lines: lines[:1] + lines[2:], lambda lines: lines + [lines[-1]], lambda lines: [b"{}"] + lines[1:], lambda lines: [b"7"] + lines[1:]])
def test_a_record_changed_by_hand_is_not_used(q, say, damage):
    q.start(3), q.next(), q.next()
    p = q.log.path
    p.write_bytes(b"\n".join(damage(p.read_bytes().splitlines())) + b"\n")
    before = p.read_bytes()
    for text in ("next patient", "who is next", "undo the last patient change", "show the queue"):
        assert "changed outside JARVIS" in say(text).text
    assert p.read_bytes() == before
    again = say("start the practice queue")
    assert again.confirm and p.read_bytes() == before
    assert "8 invented" in again.confirm().text and set(states(q).values()) == {"waiting"}
    assert [x.read_bytes() for x in p.parent.glob("events.damaged-*")] == [before]  # kept, not thrown away


@pytest.mark.parametrize("what", ["last line removed", "last two removed", "deleted", "older copy", "emptied"])
def test_missing_last_lines_are_noticed(q, say, what):  # review B3 of 6899ab8b
    q.start(3), q.next()
    p = q.log.path
    older = p.read_bytes()
    q.note("allergic to penicillin", None), q.next()
    lines = p.read_bytes().splitlines(keepends=True)
    if what == "deleted":
        p.unlink()
    else:
        p.write_bytes({"last line removed": b"".join(lines[:-1]), "last two removed": b"".join(lines[:-2]), "older copy": older, "emptied": b""}[what])
    with pytest.raises(Damaged):
        q.next()
    assert "changed outside JARVIS" in say("who is next").text and say("start the practice queue").confirm


def test_a_power_failure_between_the_two_places_is_forgiven(q, monkeypatch):
    q.start(3)
    monkeypatch.setattr(EventLog, "_keep_count", lambda self, *a: None)
    q.next()
    monkeypatch.undo()
    assert states(q)[1] == "with_doctor" and q.next()[1]


def test_a_problem_with_the_screen_is_not_called_a_problem_with_saving(q, say, monkeypatch):  # review F1
    say("start the practice queue")
    monkeypatch.setattr(opd_screen, "write", lambda *a: (_ for _ in ()).throw(PermissionError("list.js")))
    got = say("next patient")
    assert got.ok and got.text.startswith("Token 1, please.") and "saved, but I couldn't update the list on the screen" in got.text
    assert states(q)[1] == "with_doctor"


def test_when_even_the_clean_up_fails_it_says_it_cannot_tell(q, say, monkeypatch):  # review F6
    q.start(3)

    real = open

    class Stuck:
        def __init__(self, f): self.f = f
        def __getattr__(self, n): return getattr(self.f, n)
        def __enter__(self): return self
        def __exit__(self, *a): self.f.close()
        def truncate(self, size):
            if getattr(self, "wrote", False): raise OSError("disk gone")
            return self.f.truncate(size)
        def write(self, b): self.wrote = True; return self.f.write(b)
    monkeypatch.setattr("AgentCore.event_log.open", lambda path, mode="r", *a, **k: Stuck(real(path, mode)) if mode == "r+b" else real(path, mode), raising=False)
    monkeypatch.setattr("AgentCore.event_log.os.fsync", lambda fd: (_ for _ in ()).throw(OSError("disk gone")))
    assert "can't tell whether that was saved" in say("next patient").text


def test_token_zero_is_nobody(q):  # review F4
    q.start(3), q.next()
    assert q.move("away", "away", 0, "") == ("There is no token 0.", False) and "no token 0" in q.note("x", 0)[0] and states(q)[1] == "with_doctor"


@pytest.mark.parametrize("text", ["make a note about the patient that he left against advice in notepad", "write a note for the patient that he is stable in notepad",
                                  "note for this patient that he is stable in notepad", "please add a note for token five that he is allergic in my notepad."])
def test_a_note_for_notepad_never_goes_to_the_practice_list(text):  # review B1
    got = IntentRouter().classify(text).extracted_entities
    assert "skill" not in got and got["resolved_intent"].adapter == "text_editor"


def test_a_last_line_cut_by_a_power_failure_is_dropped(q):
    q.start(3), q.next()
    p = q.log.path
    p.write_bytes(p.read_bytes() + b'{"seq":2,"ts":17')
    assert states(q)[1] == "with_doctor" and q.next()[1]
    assert states(q) == {1: "done", 2: "with_doctor", 3: "waiting"} and len(p.read_bytes().splitlines()) == 3


def test_if_the_event_can_not_be_saved_nothing_happened(q, say, monkeypatch):
    q.start(3)
    monkeypatch.setattr("AgentCore.event_log.os.fsync", lambda fd: (_ for _ in ()).throw(OSError("disk full")))
    got = say("next patient")
    assert not got.ok and "couldn't save" in got.text and "nothing has changed" in got.text and set(states(q).values()) == {"waiting"}


def test_two_at_once_never_lose_or_repeat_a_patient(q):
    q.start(10)
    many = [threading.Thread(target=lambda: [OpdQueue(EventLog(q.log.path)).next() for _ in range(2)]) for _ in range(5)]
    [t.start() for t in many], [t.join() for t in many]
    assert states(q) == {**{t: "done" for t in range(1, 10)}, 10: "with_doctor"} and len(q.log.events()) == 11


def test_a_note_can_not_become_part_of_the_page(q, tmp_path):
    q.start(3), q.next(), q.note('</script><script>alert(1)</script> "x" \u2028 জ্বর', None)
    opd_screen.write(q.log.events(), q.patients(), tmp_path / "s")
    js = (tmp_path / "s" / "list.js").read_text(encoding="ascii")
    assert "<" not in js and js.startswith("show({") and js.endswith("});\n")
    assert json.loads(js[5:-3])["patients"][0]["notes"] == ['</script><script>alert(1)</script> "x" \u2028 জ্বর']
    page = opd_screen.PAGE.read_text(encoding="utf-8")
    assert "innerHTML" not in page and "http" not in re.sub(r'http-equiv', "", page) and "invented" in page


def test_the_screen_is_believed_only_when_it_shows_the_latest_step(q, say, monkeypatch):
    titles = []
    monkeypatch.setattr("platform_adapters.verify.window_titles", lambda: titles)
    monkeypatch.setattr(opd_screen, "open_window", lambda where: titles.append(f"{opd_screen.TITLE}{len(q.log.events())}, token 1") or True)
    say("start the practice queue")
    got = say("show the queue")
    assert got.ok and got.verified is True and "on the screen" in got.text
    assert "hasn't changed yet" in say("next patient").text  # the window still shows step 1
    titles[:] = [f"{opd_screen.TITLE}3"]
    assert "hasn't changed" not in say("next patient").text
    titles.clear()
    monkeypatch.setattr(opd_screen, "open_window", lambda where: True)
    monkeypatch.setattr("AgentCore.hospital.opd_screen.shows", lambda step, timeout=0: False)
    got = say("show the queue")
    assert not got.ok and got.verified is False


@pytest.mark.parametrize("text,skill", [
    ("next patient", "opd_next"), ("call the next patient", "opd_next"), ("send in the next patient please", "opd_next"), ("call token seven", "opd_call"),
    ("show me the patient list", "opd_show"), ("open the o p d list", "opd_show"), ("start a new practice queue", "opd_start"), ("start the practice cue", "opd_start"),
    ("skip this patient", "opd_away"), ("token twenty five is not here", "opd_away"), ("i am done with this patient", "opd_done"),
    ("add a note for token five that he is allergic to penicillin", "opd_note"), ("go back to the last patient", "opd_undo"), ("how many patients are waiting", "opd_who")])
def test_said_in_different_ways(text, skill):
    assert IntentRouter().classify(text).extracted_entities.get("skill") == skill


@pytest.mark.parametrize("text", ["undo that", "next song", "play the next patient", "type next patient in notepad", "who is the patient", "call mom", "open the list",
                                  "note this down in notepad", "patient is waiting outside", "remind me to call the next patient at 7 pm"])
def test_other_sentences_do_not_touch_the_list(text):
    assert not str(IntentRouter().classify(text).extracted_entities.get("skill", "")).startswith("opd")


def test_reading_while_another_copy_saves_is_no_false_alarm(q):  # review of 4d375628, F1
    import subprocess
    import sys
    q.start(3)
    q.next()
    code = ("from pathlib import Path; from AgentCore.event_log import EventLog; from AgentCore.hospital.opd_queue import OpdQueue; import sys\n"
            "q = OpdQueue(EventLog(Path(sys.argv[1])))\nfor n in range(60): q.note(f'n{n}', 1)")
    other = subprocess.Popen([sys.executable, "-c", code, str(q.log.path)])
    looks = 0
    while other.poll() is None:
        q.patients()  # raised Damaged now and then
        looks += 1
    assert other.returncode == 0 and looks > 5 and len(q.patients()[0]["notes"]) == 60
