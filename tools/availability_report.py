"""Print what installed-app detection sees on this machine.

Diagnostic for D24 ("open browser" resolved to not-installed on a Windows CI
runner). Runs the current registry and AppX enumerations separately, with
timings and any recorded failure, runs the PREVIOUS registry script too with
its exit code and stderr (evidence for why it returned nothing), and shows
whether the browser adapter's aliases match.

Usage: python tools/availability_report.py
"""
import os
import subprocess
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from platform_adapters import availability  # noqa: E402
from platform_adapters.browser_adapter import BrowserAdapter  # noqa: E402

KEYWORDS = ("chrome", "edge", "firefox", "brave", "browser", "notepad", "whatsapp", "spotify", "telegram")

# The registry script AvailabilityChecker used before the D24 fix, verbatim.
LEGACY_REGISTRY_SCRIPT = (
    "$paths = @("
    "'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
    "'HKLM:\\SOFTWARE\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*',"
    "'HKCU:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*'"
    ");"
    "Get-ItemProperty $paths -ErrorAction SilentlyContinue | "
    "Where-Object { $_.DisplayName -and $_.DisplayName.Trim() -ne '' } | "
    "Select-Object -ExpandProperty DisplayName -Unique"
)


def legacy() -> None:
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", LEGACY_REGISTRY_SCRIPT],
                           capture_output=True, text=True, timeout=60)
    except Exception as e:
        print(f"[legacy registry] could not run: {type(e).__name__}: {e}")
        return
    lines = [l for l in r.stdout.splitlines() if l.strip()]
    print(f"[legacy registry] exit {r.returncode}, {len(lines)} entries")
    for line in (r.stderr or "").strip().splitlines()[:8]:
        print(f"    stderr: {line}")


def main() -> None:
    legacy()
    for name, script in (("registry", availability._REGISTRY_SCRIPT), ("appx", availability._APPX_SCRIPT)):
        start = time.time()
        apps = availability._run_powershell(script)
        took = time.time() - start
        print(f"[{name}] {len(apps)} entries in {took:.1f}s")
        for app in apps:
            if any(k in app.lower() for k in KEYWORDS):
                print(f"    {app}")
    for f in availability.last_failures:
        print(f"[failure] {f}")

    checker = availability.AvailabilityChecker()
    print(f"BrowserAdapter aliases {BrowserAdapter.PLATFORM_ALIASES} -> installed: "
          f"{checker.is_installed(BrowserAdapter.PLATFORM_ALIASES)}")


if __name__ == "__main__":
    main()
