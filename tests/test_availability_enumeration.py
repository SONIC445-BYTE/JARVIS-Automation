"""D24: installed-app enumeration must not throw away real output because
PowerShell exited non-zero (measured on windows-latest: 414 app names
printed, exit code 1, every app then read as "not installed"), and must not
silently report "nothing installed" when the call itself fails. These run on
any OS by faking subprocess.run."""
import subprocess
import sys
import types

import pytest

from platform_adapters import availability
from platform_adapters.availability import AvailabilityChecker


def _fake_run(stdout="", returncode=0, stderr=""):
    def run(*a, **kw):
        return types.SimpleNamespace(stdout=stdout, returncode=returncode, stderr=stderr)
    return run


def test_successful_call_returns_trimmed_nonblank_lines(monkeypatch):
    monkeypatch.setattr(availability.subprocess, "run", _fake_run(" Google Chrome \n\nNotepad++\n"))
    assert availability._run_powershell("x") == ["Google Chrome", "Notepad++"]


def test_nonzero_exit_keeps_the_output_and_records_it(monkeypatch):
    availability.last_failures.clear()
    monkeypatch.setattr(availability.subprocess, "run", _fake_run("Google Chrome\nNotepad++\n", 1, ""))
    assert availability._run_powershell("Get-Something") == ["Google Chrome", "Notepad++"]
    assert availability.last_failures == [
        {"script": "Get-Something", "error": "exit 1 with 2 lines of output: (no stderr)", "lost": False}]


def test_nonzero_exit_with_no_output_is_recorded(monkeypatch):
    availability.last_failures.clear()
    monkeypatch.setattr(availability.subprocess, "run", _fake_run("", 1, "Access denied\nmore"))
    assert availability._run_powershell("Get-Something") == []
    assert availability.last_failures[0]["error"] == "exit 1 with 0 lines of output: Access denied"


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
    monkeypatch.setattr(availability, "_registry_names", lambda: None)
    checker = AvailabilityChecker()
    assert checker._installed_lower == ["google chrome", "notepad++", "microsoft.windowscalculator"]
    assert availability.last_failures == []
    assert checker.is_installed(["chrome"])


def test_registry_script_covers_all_three_uninstall_hives():
    script = availability._REGISTRY_SCRIPT
    for hive in ("HKLM:\\SOFTWARE\\Microsoft", "HKLM:\\SOFTWARE\\WOW6432Node", "HKCU:\\SOFTWARE\\Microsoft"):
        assert hive in script


class _Registry:
    """Just enough of winreg. keys: {(hive, path): {subkey: display name or None}}"""
    HKEY_LOCAL_MACHINE, HKEY_CURRENT_USER = "LM", "CU"

    def __init__(self, keys):
        self.keys = keys

    def OpenKey(self, parent, path):
        from contextlib import nullcontext
        if isinstance(parent, dict):
            return nullcontext((parent, path))
        if (parent, path) not in self.keys:
            raise OSError("missing")
        return nullcontext(self.keys[parent, path])

    def QueryInfoKey(self, key):
        return (len(key),)

    def EnumKey(self, key, i):
        return list(key)[i]

    def QueryValueEx(self, key, _name):
        value = key[0][key[1]]
        if value is None:
            raise OSError("no DisplayName")
        return (value, 1)


def test_registry_names_come_from_all_three_places():
    u = availability._UNINSTALL
    wow = u.replace("SOFTWARE", "SOFTWARE\\WOW6432Node", 1)
    reg = _Registry({("LM", u): {"a": "Google Chrome", "b": None}, ("LM", wow): {"c": " 7-Zip "},
                     ("CU", u): {"d": "Telegram Desktop", "e": "Google Chrome", "f": ""}})
    assert availability._registry_names(reg) == ["Google Chrome", "7-Zip", "Telegram Desktop"]
    assert wow == r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"


def test_an_unreadable_registry_is_not_an_empty_pc():
    assert availability._registry_names(_Registry({})) is None


def test_a_list_that_could_not_be_read_is_not_called_not_installed(monkeypatch):
    # Live run 51099911927: PowerShell was too slow, and JARVIS offered to
    # install Chrome on a PC that had it.
    from AgentCore.command_router import CommandRouter
    from AgentCore.resolution_gate import GateOutcome, ResolutionGate
    monkeypatch.setattr(availability, "_registry_names", lambda: None)

    def slow(*a, **k):
        raise availability.subprocess.TimeoutExpired("powershell", 30)
    monkeypatch.setattr(availability.subprocess, "run", slow)
    checker = availability.AvailabilityChecker()
    assert checker.incomplete is True
    got = ResolutionGate(command_router=CommandRouter(), availability_checker=checker).check("open whatsapp")
    assert got.outcome == GateOutcome.NOT_INSTALLED and got.winget_id is None
    assert "couldn't check" in got.message and "install it" not in got.message


@pytest.mark.skipif(sys.platform != "win32", reason="reads the real registry")
def test_the_direct_reading_agrees_with_powershell():
    direct, slow = set(availability._registry_names()), set(availability._run_powershell(availability._REGISTRY_SCRIPT))
    assert direct and slow <= {n.strip() for n in direct}, sorted(slow - direct)[:10]


def test_a_refused_registry_key_is_not_an_empty_one(monkeypatch):
    # Review G2: with the main list refused, JARVIS offered to install Chrome.
    class Refused(_Registry):
        def OpenKey(self, parent, path):
            if parent == "LM":
                raise PermissionError("Access is denied")
            return super().OpenKey(parent, path)
    reg = Refused({("CU", availability._UNINSTALL): {"a": "Telegram Desktop"}})
    real = availability._registry_names
    monkeypatch.setattr(availability, "_registry_names", lambda: real(reg))
    monkeypatch.setattr(availability, "_run_powershell", lambda script: ["A.Store.App"])
    checker = availability.AvailabilityChecker()
    assert checker.incomplete is True and "Telegram Desktop" in checker._installed


def test_a_failed_rescan_keeps_the_last_good_list(monkeypatch):
    # Review G3.
    monkeypatch.setattr(availability, "_registry_names", lambda: ["Google Chrome"])
    monkeypatch.setattr(availability, "_run_powershell", lambda script: ["5319275A.WhatsAppDesktop"])
    checker = availability.AvailabilityChecker()

    def lost(script):
        availability.last_failures.append({"script": "x", "error": "TimeoutExpired", "lost": True})
        return []
    monkeypatch.setattr(availability, "_registry_names", lambda: None)
    monkeypatch.setattr(availability, "_run_powershell", lost)
    checker.refresh()
    assert checker._installed == ["Google Chrome", "5319275A.WhatsAppDesktop"] and checker.incomplete is True
