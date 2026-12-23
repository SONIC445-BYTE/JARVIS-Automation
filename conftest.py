"""
Repo-wide pytest fixtures (applies to every testpath: tests/, AgentCore/,
platform_adapters/).

D20: a full test run used to leave data/logs/code_engine.jsonl and
data/level6/metrics.jsonl in the real repo tree, because
AgentCore.code_engine.audit.AuditLogger and AgentCore.level6.metrics
.Level6Metrics wrote to fixed paths. Both now honour an env var; this
autouse fixture points each at a per-test temp location, the same way
AgentCore/ui_agent/tests/conftest.py does for JARVIS_UI_ACTIONS_LOG_DIR
(commit 61b06c66). Tests that need the real default can delete the env
var with monkeypatch.
"""
import pytest


@pytest.fixture(autouse=True)
def _isolate_repo_log_writers(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_CODE_ENGINE_LOG_DIR", str(tmp_path / "code_engine_logs"))
    monkeypatch.setenv("JARVIS_LEVEL6_METRICS_PATH", str(tmp_path / "level6" / "metrics.jsonl"))
    # Boundary Ledger (v3.27): same rule, never write into data/boundary_ledger.
    monkeypatch.setenv("JARVIS_LEDGER_DIR", str(tmp_path / "boundary_ledger"))
    monkeypatch.setenv("JARVIS_LEDGER_KEY_PATH", str(tmp_path / "ledger_key" / "ledger_hash_key"))
    # The person's own choices and word list, and no connection to GitHub.
    monkeypatch.setenv("JARVIS_PERMISSIONS_FILE", str(tmp_path / "permissions.json"))
    monkeypatch.setenv("JARVIS_WORDS_UPDATE", "0")
