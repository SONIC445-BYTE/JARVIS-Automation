"""Print what installed-app detection sees on this machine.

Diagnostic for D24 (a Windows host with Chrome and Edge classified as
having no browser). Runs AvailabilityChecker's two real PowerShell
enumerations separately, so a failure of one is visible instead of
silently becoming an empty list, then shows which browser-like entries
exist and whether the browser adapter's aliases match them.

Usage: python tools/availability_report.py
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from platform_adapters import availability  # noqa: E402
from platform_adapters.browser_adapter import BrowserAdapter  # noqa: E402

KEYWORDS = ("chrome", "edge", "firefox", "brave", "browser", "notepad", "whatsapp", "spotify", "telegram")


def main() -> None:
    for name, script in (("registry", availability._REGISTRY_SCRIPT), ("appx", availability._APPX_SCRIPT)):
        start = time.time()
        apps = availability._run_powershell(script)
        took = time.time() - start
        print(f"[{name}] {len(apps)} entries in {took:.1f}s")
        for app in apps:
            if any(k in app.lower() for k in KEYWORDS):
                print(f"    {app}")

    checker = availability.AvailabilityChecker()
    print(f"BrowserAdapter aliases {BrowserAdapter.PLATFORM_ALIASES} -> installed: "
          f"{checker.is_installed(BrowserAdapter.PLATFORM_ALIASES)}")


if __name__ == "__main__":
    main()
