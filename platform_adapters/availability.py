"""
Phase 2c: AvailabilityChecker.

Enumerates installed applications on this machine -- registry uninstall
keys plus AppX/Store packages, both read-only, the same method used ad
hoc in Phase 2b step 5 -- and answers "is this platform installed?" by
matching declared aliases against installed display names. Cached at
construction; call refresh() to re-enumerate (no periodic refresh yet,
per Phase 2c scope -- startup-time enumeration is sufficient today).
"""
from __future__ import annotations

import subprocess
from typing import List, Optional

# Reads DisplayName from each uninstall key directly (D24). The previous
# script piped every key through Get-ItemProperty and returned 0 entries on a
# clean windows-latest runner (measured), and _run_powershell() turned that
# failure into a silent [] -- so every desktop app read as "not installed".
# Suspected mechanism (tools/availability_report.py prints the old script's
# exit code and stderr as evidence): Get-ItemProperty reads *all* values of
# every key, and one malformed value raises an error that
# -ErrorAction SilentlyContinue does not stop. GetValue('DisplayName') touches
# only that one value, and each key has its own try, so a bad key costs one
# entry, not all of them.
_REGISTRY_SCRIPT = (
    "$paths = @("
    "'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall',"
    "'HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall',"
    "'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall'"
    ");"
    "foreach ($p in $paths) {"
    " Get-ChildItem -Path $p -ErrorAction SilentlyContinue | ForEach-Object {"
    "  try { $n = $_.GetValue('DisplayName');"
    "   if ($n -and ([string]$n).Trim() -ne '') { ([string]$n).Trim() } } catch {}"
    " }"
    "}"
)

_APPX_SCRIPT = "Get-AppxPackage | Select-Object -ExpandProperty Name -Unique"


class AvailabilityChecker:
    def __init__(self, installed_apps: Optional[List[str]] = None):
        """installed_apps: inject a pre-enumerated list (for tests, or a
        different machine's data). When None, enumerates this machine."""
        self._installed_lower: List[str] = []
        if installed_apps is not None:
            self._installed_lower = [a.lower() for a in installed_apps]
        else:
            self.refresh()

    def refresh(self) -> None:
        last_failures.clear()
        apps = _run_powershell(_REGISTRY_SCRIPT) + _run_powershell(_APPX_SCRIPT)
        # Several hives list the same app; keep one entry each, in order.
        self._installed_lower = list(dict.fromkeys(a.lower() for a in apps))

    def is_installed(self, aliases: List[str]) -> bool:
        """True if any alias appears as a substring of any installed
        app's display name (case-insensitive)."""
        for alias in aliases:
            alias_lower = alias.lower()
            if not alias_lower:
                continue
            for app in self._installed_lower:
                if alias_lower in app:
                    return True
        return False


# Failures of the last enumeration, so they are visible (tools/
# availability_report.py, CI) instead of silently reading as "nothing is
# installed". Each entry: {"script": first 60 chars, "error": text}.
last_failures: List[dict] = []


def _run_powershell(script: str) -> List[str]:
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=30,
        )
    except Exception as e:  # not on Windows, timeout, powershell missing
        last_failures.append({"script": script[:60], "error": f"{type(e).__name__}: {e}"})
        return []
    if result.returncode != 0:
        err = (result.stderr or "").strip().splitlines()
        last_failures.append({
            "script": script[:60],
            "error": f"exit {result.returncode}: {err[0] if err else '(no stderr)'}",
        })
        return []
    return [line.strip() for line in result.stdout.splitlines() if line.strip()]
