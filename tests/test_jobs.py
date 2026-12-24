"""Jobs with a name: taught by voice, kept after a yes, run the usual way. Real router
and planner; only the connectors are fake."""
import json

import pytest

from AgentCore import agent_loop, jobs
from AgentCore.intent_router import IntentRouter
from AgentCore.memory_store import MemoryStore
from tests.test_agent_supervised import _talk

ROUTER = IntentRouter()
TEACH = "when i say morning round open notepad and then open calculator"


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(agent_loop, "_start_apps", lambda: [])
    jobs._last[:] = [0.0, []]


@pytest.fixture
def known():
    k = jobs.Jobs()
    k.keep(jobs.Job("morning round", ["open notepad", "open calculator"]))
    return k


@pytest.mark.parametrize("said,name,steps", [
    (TEACH, "morning round", ["open notepad", "open calculator"]),
    ("When I say morning round, open Notepad, open Calculator.", "morning round", ["open Notepad", "open Calculator"]),
    ("whenever i say start my day please open notepad and open calculator", "start my day", ["open notepad", "open calculator"]),
    ("when i say night mode set the brightness to 20", "night mode", ["set the brightness to 20"]),
    ("make a job called ward papers to open notepad and then type name age complaint in notepad", "ward papers", ["open notepad", "type name age complaint in notepad"]),
    ("when i say who is waiting i want you to show the practice list and then open notepad", "who is waiting", ["show the practice list", "open notepad"]),
])
def test_the_name_ends_where_the_orders_begin(said, name, steps):
    assert jobs.taught(said, ROUTER) == (name, steps, "")
    assert agent_loop.split_steps(said) == [said.strip()] and not agent_loop.is_multi_step(said)


@pytest.mark.parametrize("said,why", [
    ("when i say morning round dance and open the shop", "can't plan the step"),
    ("when i say open notepad open calculator", "already means something"), ("when i say next patient open notepad", "already means something"),
    ("when i say morning open notepad", "two to five words"), *[(f"when i say {n} open calculator", "already means something") for n in ("save it", "close it", "good night", "go to sleep", "bye bye", "shut down", "go ahead", "never mind", "save it as x")],
    ("when i say ward round note for this patient fever and then open notepad", "about a patient"), ("when i say send them home bed 4 can go home", "about a patient"),
    ("when i say be quick switch to auto mode and then open notepad", "only when you say that by itself"),
    ("when i say morning round open notepad and then do a somersault", "can't plan the step"),
])
def test_what_cannot_be_a_job(said, why):
    name, steps, wrong = jobs.taught(said, ROUTER)
    assert why in wrong and (why or not wrong or name)


def test_taught_heard_and_kept_after_a_yes():
    n, c, spoken = _talk(TEACH, "yes", "morning round", "yes")
    assert "When you say 'morning round': 1, open notepad; 2, open calculator. I'll keep these words on this PC" in spoken[0]
    assert "Okay. Say 'morning round' and I'll do it." in spoken
    assert "Here's my plan, 2 steps: 1, open notepad; 2, open calculator. Shall I start? Say yes or no." in spoken
    assert [x[0] for x in n.calls] == ["open_app"] and [x[0] for x in c.calls] == ["open_app"]


def test_without_a_yes_nothing_is_kept():
    _talk(TEACH, "no")
    assert jobs.Jobs().all() == [] and not (jobs.folder() / "memory_store.json").exists()


def test_a_job_gives_no_permission(known):
    """The same questions as for the same words said one by one."""
    known.keep(jobs.Job("ward papers", ["open notepad", "type fever in notepad", "close notepad"]))
    for mode in ("supervised", "auto"):
        n, _, spoken = _talk("ward papers", *(["yes"] if mode == "supervised" else []), "no", mode=mode)
        m, _, one_by_one = _talk("open notepad and then type fever in notepad and then close notepad", *(["yes"] if mode == "supervised" else []), "no", mode=mode)
        assert n.calls == m.calls and spoken == one_by_one
    n, c, _ = _talk("morning round", mode="dry_run")
    assert n.calls == c.calls == []


def test_the_name_must_be_the_whole_sentence(known):
    n, _, _ = _talk("the morning round is at nine", "yes")
    assert n.calls == []


def test_a_name_that_sounds_nearly_the_same_is_asked_about(known):
    n, _, spoken = _talk("morning rounds", "no")
    assert spoken[0] == "Do you mean the job 'morning round'? Say yes or no." and n.calls == []
    n, _, spoken = _talk("morning rounds", "yes", "yes")
    assert [x[0] for x in n.calls] == ["open_app"]


def test_teaching_the_same_name_again_says_what_it_replaces(known):
    _, _, spoken = _talk("when i say morning round open calculator", "yes")
    assert "That replaces the job I know by this name: 1, open notepad; 2, open calculator." in spoken[0]
    assert [j.steps for j in known.all()] == [["open calculator"]]


def test_calling_what_was_just_done():
    _, _, spoken = _talk("open notepad and then open calculator", "yes", "call that morning round", "yes")
    assert spoken[-1] == "Okay. Say 'morning round' and I'll do it." and jobs.Jobs().find("Morning round, please").steps == ["open notepad", "open calculator"]
    jobs._last[:] = [0.0, []]
    assert "I don't have a job of several steps" in _talk("save that as a job called evening round")[2][0]
    assert jobs.call_that("call that nurse") == "call that nurse"
    jobs.finished(["open notepad", "open calculator"], ROUTER)
    for said in ("call that a fracture", "call it a day", "call that patient again"):
        assert jobs.call_that(said) == said


def test_said_once_when_the_same_steps_come_back():
    job = ("open notepad and then open calculator", "yes")
    said = [_talk(*job)[2][-1] for _ in range(5)]
    assert [("You've had me do these 2 steps 3 times" in s) for s in said] == [False, False, True, False, False]


def test_what_was_typed_is_not_counted():
    for _ in range(3):
        spoken = _talk("open notepad and type asha das fever in notepad", "yes", "yes")[2]
    assert "3 times" not in " ".join(spoken) and not (jobs.folder() / "memory_store.json").exists()


def test_a_stopped_job_is_not_counted_and_has_no_name():
    _talk("open notepad and then type fever in notepad", "yes", "no")
    assert jobs.last_steps() == []


def test_show_tell_and_forget(known):
    _, _, spoken = _talk("what jobs do you know", "what is in the job morning round", "forget the job morning round", "yes", "what jobs do you know", "morning round")
    assert spoken[0].startswith("I know 1 job: 'morning round'.") and spoken[1] == "'morning round': 1, open notepad; 2, open calculator."
    assert spoken[2].startswith("Forget the job 'morning round'") and spoken[3] == "Okay, I've forgotten 'morning round'." and spoken[4].startswith("I don't know any jobs yet.")
    assert known.all() == []


def test_forgetting_asks_and_a_wrong_name_forgets_nothing(known):
    assert "nothing to forget" in _talk("forget the job evening clinic")[2][0]
    _talk("forget the job morning round", "no")
    assert len(known.all()) == 1


def test_the_words_are_encrypted_on_the_disk(known):
    kept = (jobs.folder() / "memory_store.json").read_text(encoding="utf-8")
    assert "morning" not in kept and "notepad" not in kept and json.loads(kept)["encrypted"]


def test_a_changed_file_is_told_and_never_replaced(known, monkeypatch):
    f = jobs.folder() / "memory_store.json"
    data = json.loads(f.read_text(encoding="utf-8"))
    data["content"] = data["content"][:-8] + "AAAAAAA="
    f.write_text(json.dumps(data), encoding="utf-8")
    before = f.read_bytes()
    assert "can't get at my jobs" in _talk("what jobs do you know")[2][0]
    n, _, spoken = _talk(TEACH, "yes")
    assert "can't get at my jobs" in spoken[0] and f.read_bytes() == before
    n, _, _ = _talk("open notepad and then open calculator", "yes")  # everything else still works
    assert [x[0] for x in n.calls] == ["open_app"]


def test_a_full_disk_is_told(monkeypatch):
    import os
    monkeypatch.setattr("AgentCore.memory_store.os.replace", lambda *a: (_ for _ in ()).throw(OSError(28, "no space")))
    assert "can't get at my jobs" in _talk(TEACH, "yes")[2][-1]


def test_an_order_is_never_taken_for_a_name_that_sounds_like_it(known):
    known.keep(jobs.Job("close it up", ["open calculator"]))
    n, c, spoken = _talk("open notepad", "close it", "yes")
    assert [x[0] for x in n.calls] == ["open_app", "close_app"] and c.calls == [] and not any("Do you mean" in s for s in spoken)


def test_a_half_written_file_is_told_once(known):
    (jobs.folder() / "memory_store.json").write_text("{half")
    _, _, spoken = _talk("what jobs do you know", "what jobs do you know")
    assert "was damaged. I put it aside as memory_store.json.damaged-" in spoken[0] and [("damaged" in s) for s in spoken].count(True) == 1
    assert [p.read_text() for p in jobs.folder().glob("*.damaged-*")] == ["{half"]


def test_a_file_that_cannot_be_opened_just_now_is_a_good_file(known, monkeypatch):
    import builtins
    real, f = builtins.open, jobs.folder() / "memory_store.json"
    jobs._seen[:] = [None, []]
    before = f.read_bytes()
    monkeypatch.setattr(builtins, "open", lambda p, *a, **k: (_ for _ in ()).throw(PermissionError(13, "in use")) if str(p) == str(f) else real(p, *a, **k))
    assert "can't get at my jobs" in _talk("what jobs do you know")[2][0]
    monkeypatch.undo()
    assert f.read_bytes() == before and not list(f.parent.glob("*.damaged-*"))


@pytest.mark.parametrize("planted", [{"version": 1, "records": {}}, {"encrypted": True, "content": "AAAA"}])
def test_a_file_from_somebody_else_is_never_read(known, planted):
    f = jobs.folder() / "memory_store.json"
    f.write_text(json.dumps(planted))
    n, _, spoken = _talk("what jobs do you know", "morning round")
    assert "can't get at my jobs" in spoken[0] and n.calls == [] and json.loads(f.read_text()) == planted


def test_the_name_is_not_in_the_audit_trail(monkeypatch):
    from AgentCore.skills import jobs as skill
    seen = []
    monkeypatch.setattr(skill, "audit_skill", lambda *a: seen.append(a) or "")
    _talk("open notepad and then open calculator", "yes", "call that asha das", "yes", "forget the job asha das", "yes")
    assert len(seen) == 2 and "asha" not in str(seen).lower()


def test_a_broken_file_is_put_aside(tmp_path):
    (tmp_path / "memory_store.json").write_text("{half")
    MemoryStore(store_dir=tmp_path, encryption_key=b"k" * 32).set("a", 1)
    assert [p.read_text() for p in tmp_path.glob("*.damaged-*")] == ["{half"]


def test_a_phone_can_neither_teach_nor_run():
    from AgentCore.remote import gate
    assert not {"job_teach", "job_call", "job_forget", "job_list", "job_tell"} & (gate._AT_ONCE | set(gate._AFTER_A_YES))


@pytest.mark.parametrize("said", ["when i say hello she smiles", "if i tell you my symptoms can you check them", "call that nurse", "call that stable angina", "call it a day", "call this patient", "call that number", "what does metformin do", "delete the file", "forget it", "call the next patient", "call mom", "if i say no what happens"])
def test_other_sentences(said):
    assert not agent_loop._skill_for(said).startswith("job")
