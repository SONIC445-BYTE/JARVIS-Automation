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

_REGISTRY_SCRIPT = (
    "$paths = @("
    "'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
    "'HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
    "'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*'"
    ");"
    "Get-ItemProperty $paths -ErrorAction SilentlyContinue | "
    "Where-Object { $_.DisplayName -and $_.DisplayName.Trim() -ne '' } | "
    "Select-Object -ExpandProperty DisplayName -Unique"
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


# Problems from the last enumeration, so they are visible (tools/
# availability_report.py, CI) instead of silently reading as "nothing is
# installed". Each entry: {"script": first 60 chars, "error": text}.
last_failures: List[dict] = []


def _run_powershell(script: str) -> List[str]:
    """Run a read-only PowerShell enumeration and return its output lines.

    D24: a non-zero exit code is NOT treated as "no output". Measured on a
    clean windows-latest runner, the registry script printed 414 app names
    and still exited 1 with empty stderr (PowerShell -Command reports the
    errors that -ErrorAction SilentlyContinue swallowed, e.g. an unreadable
    key, through its exit code). The old code discarded stdout on any
    non-zero exit, so every desktop app read as "not installed". Output is
    now kept; the exit code is recorded in last_failures for visibility.
    """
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
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if result.returncode != 0:
        err = (result.stderr or "").strip().splitlines()
        last_failures.append({
            "script": script[:60],
            "error": f"exit {result.returncode} with {len(lines)} lines of output: "
                     f"{err[0] if err else '(no stderr)'}",
        })
    return lines
