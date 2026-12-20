"""D24: installed-app enumeration must not silently report "nothing is
installed" when its PowerShell call fails, and the registry scan must read
DisplayName per key (the old Get-ItemProperty pipeline returned 0 entries on
a clean Windows runner). These run on any OS by faking subprocess.run."""
import subprocess
import types

from platform_adapters import availability
from platform_adapters.availability import AvailabilityChecker


def _fake_run(stdout="", returncode=0, stderr=""):
    def run(*a, **kw):
        return types.SimpleNamespace(stdout=stdout, returncode=returncode, stderr=stderr)
    return run


def test_successful_call_returns_trimmed_nonblank_lines(monkeypatch):
    monkeypatch.setattr(availability.subprocess, "run", _fake_run(" Google Chrome \n\nNotepad++\n"))
    assert availability._run_powershell("x") == ["Google Chrome", "Notepad++"]


def test_nonzero_exit_is_recorded_not_hidden(monkeypatch):
    availability.last_failures.clear()
    monkeypatch.setattr(availability.subprocess, "run", _fake_run("", 1, "Specified cast is not valid.\nmore"))
    assert availability._run_powershell("Get-Something") == []
    assert availability.last_failures == [
        {"script": "Get-Something", "error": "exit 1: Specified cast is not valid."}]


def test_exception_is_recorded_not_hidden(monkeypatch):
    availability.last_failures.clear()

    def boom(*a, **kw):
        raise subprocess.TimeoutExpired(cmd="powershell", timeout=30)
    monkeypatch.setattr(availability.subprocess, "run", boom)
    assert availability._run_powershell("Get-Slow") == []
    assert availability.last_failures[0]["error"].startswith("TimeoutExpired")


def test_refresh_dedupes_across_hives_and_clears_old_failures(monkeypatch):
    availability.last_failures.append({"script": "old", "error": "stale"})
    outputs = iter([["Google Chrome", "Notepad++", "Google Chrome"], ["Microsoft.WindowsCalculator"]])
    monkeypatch.setattr(availability, "_run_powershell", lambda script: next(outputs))
    checker = AvailabilityChecker()
    assert checker._installed_lower == ["google chrome", "notepad++", "microsoft.windowscalculator"]
    assert availability.last_failures == []
    assert checker.is_installed(["chrome"])


def test_registry_script_reads_displayname_per_key_not_get_itemproperty():
    script = availability._REGISTRY_SCRIPT
    assert "Get-ItemProperty" not in script
    assert "GetValue('DisplayName')" in script
    assert "try" in script and "catch" in script
    for hive in ("HKLM:\\SOFTWARE\\Microsoft", "HKLM:\\SOFTWARE\\WOW6432Node", "HKCU:\\SOFTWARE\\Microsoft"):
        assert hive in script
