"""
D20: the code-engine audit log and Level6 metrics must be redirectable, so
that a test run never writes into the real repo tree.

These test the mechanism itself: if the redirect silently stopped working,
the suite would go back to writing into data/ with nothing failing.
"""
import json
import os

from AgentCore.code_engine.audit import AuditLogger
from AgentCore.level6.metrics import Level6Metrics

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_code_engine_audit_log_honours_env_dir(tmp_path, monkeypatch):
    target = tmp_path / "ce"
    monkeypatch.setenv("JARVIS_CODE_ENGINE_LOG_DIR", str(target))
    logger = AuditLogger()
    assert logger.log_file == os.path.join(str(target), "code_engine.jsonl")
    logger.log_event("test_event", {"k": "v"})
    lines = (target / "code_engine.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(lines[-1])["event_type"] == "test_event"


def test_code_engine_audit_log_default_is_repo_data_logs(monkeypatch):
    monkeypatch.delenv("JARVIS_CODE_ENGINE_LOG_DIR", raising=False)
    # Stub mkdir so checking the default creates nothing in the repo itself.
    made = []
    import AgentCore.code_engine.audit as audit_mod
    monkeypatch.setattr(audit_mod.os, "makedirs", lambda p, exist_ok=False: made.append(p))
    monkeypatch.setattr(audit_mod.os.path, "exists", lambda p: False)
    logger = AuditLogger()
    expected_dir = os.path.join(REPO_ROOT, "data", "logs")
    assert logger.log_file == os.path.join(expected_dir, "code_engine.jsonl")
    assert made == [expected_dir]


def test_explicit_log_dir_still_wins_over_env(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_CODE_ENGINE_LOG_DIR", str(tmp_path / "env"))
    logger = AuditLogger(log_dir=str(tmp_path / "explicit"))
    assert logger.log_file == os.path.join(str(tmp_path / "explicit"), "code_engine.jsonl")


def test_level6_metrics_honours_env_path(tmp_path, monkeypatch):
    target = tmp_path / "l6" / "metrics.jsonl"
    monkeypatch.setenv("JARVIS_LEVEL6_METRICS_PATH", str(target))
    metrics = Level6Metrics()
    assert metrics.log_path == str(target)
    metrics.log_metric("test_metric", {"n": 1})
    assert json.loads(target.read_text(encoding="utf-8").splitlines()[-1])["event"] == "test_metric"


def test_level6_metrics_default_when_env_unset(tmp_path, monkeypatch):
    monkeypatch.delenv("JARVIS_LEVEL6_METRICS_PATH", raising=False)
    # The default is relative to the working directory; run it from a temp
    # dir so the check itself writes nothing into the repo.
    monkeypatch.chdir(tmp_path)
    metrics = Level6Metrics()
    assert metrics.log_path == "data/level6/metrics.jsonl"
    assert (tmp_path / "data" / "level6").is_dir()


def test_level6_metrics_explicit_path_wins(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_LEVEL6_METRICS_PATH", str(tmp_path / "env.jsonl"))
    metrics = Level6Metrics(str(tmp_path / "explicit.jsonl"))
    assert metrics.log_path == str(tmp_path / "explicit.jsonl")
