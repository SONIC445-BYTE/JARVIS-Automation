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

import os
import re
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
        self._installed: List[str] = []
        self._classic: List[str] = []
        self._store: List[str] = []
        self.incomplete = False
        if installed_apps is not None:
            self._installed = list(dict.fromkeys(installed_apps))
            self._installed_lower = [a.lower() for a in self._installed]
        else:
            self.refresh()

    def refresh(self) -> None:
        last_failures.clear()
        names = _registry_names()
        if names is None:
            names = _run_powershell(_REGISTRY_SCRIPT)
        classic_lost = any(f.get("lost") for f in last_failures)
        store = _run_powershell(_APPX_SCRIPT)
        store_lost = any(f.get("lost") for f in last_failures[-1:]) if not store else False
        # A list that couldn't be read never replaces a good one (review G3).
        self._classic = names + self._classic if classic_lost else names
        self._store = store + self._store if store_lost else store
        apps = self._classic + self._store
        #: A list that couldn't be read is not an empty PC (live run 51099911927:
        #: PowerShell was too slow, and JARVIS said Chrome wasn't installed).
        self.incomplete = any(f.get("lost") for f in last_failures)
        # Several hives list the same app; keep one entry each, in order.
        self._installed = list(dict.fromkeys(apps))
        self._installed_lower = list(dict.fromkeys(a.lower() for a in apps))

    def is_available(self, adapter_cls, key: str = "") -> bool:
        """Can this connector run on this PC? Uses the connector's declared
        INSTALL_REQUIREMENT (D25): "builtin" ships with Windows; "playwright"
        needs Playwright's browser download; ("app", patterns) needs an
        installed app whose real name matches one pattern (case-insensitive
        regex, anchored by the pattern itself). A connector that declares
        nothing falls back to the old alias-substring check."""
        req = getattr(adapter_cls, "INSTALL_REQUIREMENT", None)
        if not req:
            return self.is_installed(getattr(adapter_cls, "PLATFORM_ALIASES", None) or [key])
        kind = req[0]
        if kind == "builtin":
            return True
        if kind == "playwright":
            return _playwright_browsers_present()
        if kind == "app":
            return self.matches_any(req[1])
        return False

    def matches_any(self, patterns) -> bool:
        compiled = [re.compile(p, re.IGNORECASE) for p in patterns]
        return any(rx.search(name) for name in self._installed for rx in compiled)

    def is_installed(self, aliases: List[str]) -> bool:
        """Legacy: True if any alias appears as a substring of any
        installed app's display name (case-insensitive). Only used for a
        connector with no INSTALL_REQUIREMENT -- see is_available()."""
        for alias in aliases:
            alias_lower = alias.lower()
            if not alias_lower:
                continue
            for app in self._installed_lower:
                if alias_lower in app:
                    return True
        return False


def _playwright_browsers_present() -> bool:
    """Playwright keeps its own browsers in PLAYWRIGHT_BROWSERS_PATH, else
    %LOCALAPPDATA%\\ms-playwright on Windows (~/.cache/ms-playwright
    elsewhere). Present = that folder holds a chromium-* build."""
    root = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if not root:
        base = os.environ.get("LOCALAPPDATA") or os.path.join(os.path.expanduser("~"), ".cache")
        root = os.path.join(base, "ms-playwright")
    try:
        return any(n.startswith("chromium") for n in os.listdir(root))
    except OSError:
        return False


# Problems from the last enumeration, so they are visible (tools/
# availability_report.py, CI) instead of silently reading as "nothing is
# installed". Each entry: {"script": first 60 chars, "error": text}.
last_failures: List[dict] = []


_UNINSTALL = r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"


def _registry_names(winreg=None) -> Optional[List[str]]:
    """The names in "Installed apps", read straight from the registry: the
    same three places as _REGISTRY_SCRIPT, in well under a second instead of
    the time PowerShell takes to start. None if they can't be read at all."""
    if winreg is None:
        try:
            import winreg
        except ImportError:
            return None
    names, read_any = [], False
    for hive, path in ((winreg.HKEY_LOCAL_MACHINE, _UNINSTALL),
                       (winreg.HKEY_LOCAL_MACHINE, _UNINSTALL.replace("SOFTWARE", "SOFTWARE\\WOW6432Node", 1)),
                       (winreg.HKEY_CURRENT_USER, _UNINSTALL)):
        try:
            with winreg.OpenKey(hive, path) as root:
                read_any = True
                for i in range(winreg.QueryInfoKey(root)[0]):
                    try:
                        with winreg.OpenKey(root, winreg.EnumKey(root, i)) as app:
                            name = str(winreg.QueryValueEx(app, "DisplayName")[0]).strip()
                    except OSError:
                        continue  # no display name, or an unreadable entry
                    if name:
                        names.append(name)
        except FileNotFoundError:
            continue  # this PC simply has no such key
        except OSError as e:  # refused: apps listed there would look missing (review G2)
            last_failures.append({"script": path[:60], "error": f"{type(e).__name__}: {e}", "lost": True})
    return list(dict.fromkeys(names)) if read_any else None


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
        last_failures.append({"script": script[:60], "error": f"{type(e).__name__}: {e}", "lost": True})
        return []
    lines = [line.strip() for line in result.stdout.splitlines() if line.strip()]
    if result.returncode != 0:
        err = (result.stderr or "").strip().splitlines()
        last_failures.append({
            "script": script[:60],
            "error": f"exit {result.returncode} with {len(lines)} lines of output: "
                     f"{err[0] if err else '(no stderr)'}",
            "lost": not lines,
        })
    return lines
