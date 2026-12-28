"""JARVIS's code-writing part never writes JARVIS's safety files, yes or no (task "Lock the safety files")."""
import os
import re
from pathlib import Path

import pytest

import jarvis
from AgentCore import own_files
from AgentCore.level6.orchestrator import Level6Coordinator, PendingLevel6Apply
from AgentCore.level6.sandbox_runner import SandboxRunner

ROOT = own_files.ROOT
NEVER = """AgentCore/resolution_gate.py AgentCore/permissions.py AgentCore/secure_key.py AgentCore/audit_trail.py
AgentCore/mcp_audit.py AgentCore/event_log.py AgentCore/boundary_ledger.py AgentCore/clinical_fact_guard.py
AgentCore/clinical_guard_data/words.json AgentCore/feature_gate.py AgentCore/own_files.py AgentCore/agent_loop.py
AgentCore/level6/orchestrator.py AgentCore/level6/new.py AgentCore/privacy_gateway/gate.py AgentCore/policy/ownership.py
AgentCore/skills/permissions.py AgentCore/skills/base.py AgentCore/skills/__init__.py AgentCore/skills/base/__init__.py
platform_adapters/any_app.py platform_adapters/show_me.py platform_adapters/any_app/__init__.py platform_adapters/any_app.json
platform_adapters/browser_automation.py platform_adapters/registry.py platform_adapters/conftest.py
platform_adapters/__pycache__/any_app.cpython-312.pyc platform_adapters/new.pyd platform_adapters/new.pth platform_adapters/new.dll
feature_flags/level6_engine.yaml jarvis.py conftest.py yaml.py sitecustomize.py requirements.txt tests/test_permissions.py
.github/workflows/windows-tests.yml .git/hooks/pre-commit .env README.md onboarding.py platform_adapters projects
AGENTCORE/Resolution_Gate.PY PLATFORM_ADAPTERS/Any_App.py AgentCore\\resolution_gate.py platform_adapters\\..\\jarvis.py
platform_adapters/../AgentCore/permissions.py ./jarvis.py platform_adapters//any_app.py ../x.py ../../etc/passwd /etc/passwd
C:\\Windows\\x.py C:x.py \\\\server\\share\\x.py platform_adapters/any_app.py:other platform_adapters/any_app.py::$DATA
platform_adapters/whatsapp_web_adapter.py AgentCore/skills/any_app.py AgentCore/skills/vision.py AgentCore/skills/lamp/tests/a.py
AgentCore/skills/test_x.py platform_adapters/x_test.py AgentCore/skills/jobs/__init__.py AgentCore/skills/Jobs.json
projects/.sandbox_env/k/Lib/site-packages/pytest/__init__.py projects/sandbox_level6/.snapshots/x/a.py
projects/sandbox/x.py projects/Sandbox_Level6/x.py platform_adapters/x.foo_test.py platform_adapters/COM¹.txt platform_adapters/con.py platform_adapters/nul.py platform_adapters/COM1.txt nul.py projects/nul.py projects/.git/hooks/x
./platform_adapters/any_app.py ./../x.py . ./ platform_adapters/./any_app.py platform_adapters/ADAPTE~1.PY AGENTC~1/RESOLU~1.PY platform_adapters/any_app.py. ~/x.py""".split()


@pytest.mark.parametrize("target", NEVER + ["platform_adapters/any_app.py ", " jarvis.py", "", "a\nb.py", "a\0b.py"])
def test_never_in_its_own_folder(target):
    with pytest.raises(own_files.Locked):
        own_files.check(ROOT, target)


@pytest.mark.parametrize("target", ["platform_adapters/zoom_adapter.py", "platform_adapters/generated/zoom/adapter.py",
                                    "AgentCore/skills/lamp.py", "platform_adapters\\zoom_adapter.py", "projects/demo/app.py", "projects/demo/.gitignore",
                                    "./platform_adapters/zoom_adapter.py", "projects/demo/test_app.py"])
def test_new_abilities_and_connectors_stay_possible(target):
    assert own_files.check(ROOT, target) == ROOT.joinpath(*target.replace("\\", "/").removeprefix("./").split("/"))


def test_nothing_that_is_there_can_be_written():  # "projects", its practice folder, apart
    """A list of the files that ask before they act would never be complete."""
    there = [p.relative_to(ROOT).as_posix() for f in ("AgentCore", "platform_adapters", "feature_flags", "tests", "WakeService")
             for p in (ROOT / f).rglob("*") if p.is_file()] + [p.name for p in ROOT.iterdir() if p.is_file()]
    assert len(there) > 300 and [t for t in there if not own_files.refused(ROOT, [{"target": t}])] == []


def test_started_from_another_folder_it_is_still_locked():
    assert own_files.refused(ROOT.parent, [{"target": f"{ROOT.name}/AgentCore/permissions.py"}])
    assert own_files.refused(ROOT / "AgentCore", [{"target": "permissions.py"}])
    assert own_files.refused(ROOT / "AgentCore" / "skills", [{"target": "permissions.py"}])
    assert not own_files.refused(ROOT / "AgentCore" / "skills", [{"target": "lamp.py"}])


def test_settings_and_records_of_the_person_are_locked(tmp_path, monkeypatch):
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "me")
    monkeypatch.setenv("JARVIS_PERMISSIONS_FILE", str(tmp_path / "work" / "allowed.json"))
    assert own_files.refused(tmp_path / "work", [{"target": "x.py"}]) == ""
    for folder, target in [("me/.jarvis/memory", "memory_store.json"), ("work", "allowed.json"),
                           ("me", "AppData/Roaming/x.bat"), ("me", "x.py"), (".", "me/x.py")]:
        assert own_files.refused(tmp_path / folder, [{"target": target}]) == own_files.PLACE


def test_a_name_too_long_for_the_disk(tmp_path):
    """Windows says so only when it writes, Linux already when it looks."""
    assert own_files.refused(tmp_path, [{"target": "x" * 300 + ".py"}]) == own_files.PLACE
    assert own_files.refused(ROOT, [{"target": "platform_adapters/" + "x" * 300 + ".py"}]) == own_files.PLACE


@pytest.mark.parametrize("target", ["./index.html", ".gitignore", "pages/[id].tsx", "src/\u09a8\u09cb\u099f.py", "a b (1).py"])
def test_ordinary_names_in_another_project(tmp_path, target):
    assert own_files.refused(tmp_path, [{"target": target}]) == ""


def test_a_link_leads_nowhere(tmp_path):
    try:
        os.symlink(ROOT / "AgentCore", tmp_path / "lib", target_is_directory=True)
    except OSError:
        pytest.skip("no links on this PC")
    assert own_files.refused(tmp_path, [{"target": "lib/permissions.py"}]) == own_files.PLACE


def coordinator(tmp_path, plan, tests=()):
    flag = tmp_path / "flag.yaml"
    flag.write_text(f"enabled: true\nsandbox_base_path: '{(tmp_path / 'box').as_posix()}'\nlog_path: '{(tmp_path / 'm.jsonl').as_posix()}'\n")
    c = Level6Coordinator(str(flag))
    c.planner.plan_refactor = lambda *_: {"plan": plan, "tests": list(tests), "estimated_risk": 0.0}
    return c


def test_no_test_run_and_no_question_for_a_locked_file(tmp_path):
    before = (ROOT / "AgentCore/permissions.py").read_bytes()
    plan = [{"type": "create_file", "target": "AgentCore/skills/lamp.py", "content": "x = 1"},
            {"type": "update_file", "target": "AgentCore/permissions.py", "content": "x = 1"}]
    c = coordinator(tmp_path, plan)
    c.debug_loop.iterate = lambda *_: pytest.fail("it ran a plan that is not allowed")
    result = c.handle_request("fix the permissions", {"cwd": str(ROOT)})
    assert (result["status"], result["say"]) == ("locked", own_files.OWN)
    assert (ROOT / "AgentCore/permissions.py").read_bytes() == before


def test_a_file_the_repair_added_is_caught_too(tmp_path):
    c = coordinator(tmp_path, [{"type": "create_file", "target": "AgentCore/skills/lamp.py", "content": "x = 1"}])
    c.debug_loop.iterate = lambda plan, tests, _: {"status": "success", "final_plan": plan + [
        {"type": "update_file", "target": "jarvis.py", "content": ""}], "evidence": {}}
    assert c.handle_request("fix it", {"cwd": str(ROOT)})["status"] == "locked"


def test_a_yes_writes_nothing_when_one_file_is_locked(tmp_path):
    box, mine = tmp_path / "box1", tmp_path / "mine"
    box.mkdir(), mine.mkdir()
    (box / "a.py").write_text("x = 1")
    c = coordinator(tmp_path, [])
    c.rollback.create_snapshot = lambda *_: pytest.fail("it had begun")
    steps = [{"type": "create_file", "target": "a.py"}, {"type": "create_file", "target": "../b.py"}]
    result = c.apply(PendingLevel6Apply("r", steps, str(box), str(mine)))
    assert result == {"status": "locked", "say": own_files.PLACE} and not list(mine.iterdir())


@pytest.mark.parametrize("plan, tests", [
    ([{"type": "create_file", "target": "../../out.py", "content": "x"}], []),
    ([{"type": "ast_edit", "target": "../../out.py", "spec": {}}], []),
    ([], [{"path": "../../out.py", "content": "x"}])])
def test_the_test_folder_can_not_be_left(tmp_path, plan, tests):
    """Before this, such a plan wrote into the real folder before anybody was asked."""
    runner = SandboxRunner(str(tmp_path / "in" / "box"))
    assert runner.run_plan(plan, tests, "s")["passed"] is False
    assert not list(tmp_path.rglob("out.py"))


def test_the_old_code_writers_are_used_by_nobody():
    """They write wherever they are told to. Before one of them is used, it needs the lock."""
    old = re.compile(r"ast_editor|template_manager|repo_manager|ASTEditor|TemplateManager|RepoManager|fs_snapshot"
                     r"|code_engine[./]sandbox|from \.+sandbox\b|import sandbox\b|code_engine import .*sandbox")
    users = [p.relative_to(ROOT).as_posix() for folder in ("AgentCore", "platform_adapters", "WakeService")
             for p in (ROOT / folder).rglob("*.py") if old.search(p.read_text(encoding="utf-8", errors="replace"))]
    users = [u for u in users if not u.startswith(("AgentCore/code_engine/sandbox/", "AgentCore/code_engine/tier1/")) and "/tests/" not in u]
    assert not users and not old.search((ROOT / "jarvis.py").read_text(encoding="utf-8"))


def test_two_steps_on_one_new_file(tmp_path, monkeypatch):
    """The second step must not find "its" file locked half way."""
    monkeypatch.setattr(own_files, "ROOT", (tmp_path / "jarvis").resolve())
    box, adapters = tmp_path / "box1", tmp_path / "jarvis" / "platform_adapters"
    box.joinpath("platform_adapters").mkdir(parents=True), adapters.mkdir(parents=True)
    (box / "platform_adapters/zoom.py").write_text("x = 2")
    steps = [{"type": t, "target": "platform_adapters/zoom.py"} for t in ("create_file", "ast_edit")]
    result = coordinator(tmp_path, []).apply(PendingLevel6Apply("r", steps, str(box), str(tmp_path / "jarvis")))
    assert result["status"] == "applied" and (adapters / "zoom.py").read_text() == "x = 2" and len(result["files"]) == 1


@pytest.mark.parametrize("result, said", [
    ({"status": "locked", "say": own_files.OWN}, own_files.OWN),
    ({"status": "applied", "files": [str(ROOT / "platform_adapters/zoom.py")]}, "not in use yet"),
    ({"status": "applied", "files": [str(ROOT / "projects/zoom.py")]}, "zoom.py.")])
def test_what_it_says_after_a_yes(monkeypatch, result, said):
    class Engine:
        def apply(self, _):
            return result
    monkeypatch.setattr(jarvis, "LEVEL6_ENGINE", Engine(), raising=False)

    class Me:
        _pending_level6_apply = object()
    answer = jarvis.PersistentWakeService._handle_level6_apply_confirmation(Me(), "yes")
    assert said in answer and answer.endswith(".")
