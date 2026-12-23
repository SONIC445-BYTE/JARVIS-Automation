"""The weekly job runs other people's code (review F1). Such a job must never be able
to write to the repository, and only main may write what JARVIS reads."""
from pathlib import Path

import yaml

JOB = yaml.safe_load((Path(__file__).resolve().parent.parent / ".github" / "workflows" / "vocabulary.yml").read_text(encoding="utf-8"))


def _runs(job):
    return "\n".join(s.get("run", "") for s in job["steps"])


def test_a_job_that_installs_anything_can_only_read():
    assert JOB["permissions"] == {"contents": "read"}
    for name, job in JOB["jobs"].items():
        if job.get("permissions", {}).get("contents") == "write":
            assert "pip" not in _runs(job) and "curl" not in _runs(job), name
        else:
            checkout = [s for s in job["steps"] if str(s.get("uses", "")).startswith("actions/checkout")]
            assert all(s["with"]["persist-credentials"] is False for s in checkout), name
    assert [n for n, j in JOB["jobs"].items() if "permissions" in j] == ["publish"]


def test_only_main_writes_the_list_jarvis_reads():
    assert JOB["env"]["TARGET"] == "${{ github.ref == 'refs/heads/main' && 'vocabulary' || 'vocabulary-draft' }}"
    assert "git push -q origin HEAD:$TARGET" in _runs(JOB["jobs"]["publish"])


def test_what_is_installed_has_a_fixed_version():
    for job in JOB["jobs"].values():
        for line in _runs(job).splitlines():
            if "pip install" in line:
                assert "--require-hashes" in line or all("==" in w for w in line.split("-q", 1)[1].split()), line
