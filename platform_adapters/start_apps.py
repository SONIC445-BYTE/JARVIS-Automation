"""
Launch an installed app the way the Start menu does (v3.24, review N1).

`Get-StartApps` lists every Start-menu app with its AppID: a Store app's
AppUserModelID (e.g. 5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App) or a normal
program's ID/shortcut path. `explorer.exe shell:AppsFolder\\<AppID>` opens
either kind, so one launch path covers both the Store and the classic
installer of the same app -- which is what lets a connector's
INSTALL_REQUIREMENT accept both without lying about whether it can open it.
"""
from __future__ import annotations

import json
import re
import subprocess
from typing import Dict, Iterable, List, Optional

_SCRIPT = "Get-StartApps | Select-Object Name, AppID | ConvertTo-Json -Compress"


#: The last list Windows gave, for when it doesn't answer (a busy PC can need over
#: 15 seconds), and whether the last question was answered.
_seen: Dict[str, object] = {"apps": [], "answered": True}


def answered() -> bool:
    """False: the last list is an old one or empty because Windows didn't answer, so an
    app that isn't in it may still be there."""
    return bool(_seen["answered"])


def list_start_apps(timeout: float = 15.0) -> List[Dict[str, str]]:
    """The apps of the Start menu; the last list again if Windows doesn't answer now;
    [] if it never did (or this isn't Windows)."""
    apps = _ask_windows(timeout)
    _seen["answered"] = apps is not None
    if apps is not None:
        _seen["apps"] = apps
    return list(_seen["apps"])  # type: ignore[call-overload]


def _ask_windows(timeout: float) -> Optional[List[Dict[str, str]]]:
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", _SCRIPT],
                             capture_output=True, text=True, timeout=timeout).stdout.strip()
        data = json.loads(out)
    except Exception:
        return None
    if isinstance(data, dict):
        data = [data]
    return [{"Name": str(d.get("Name") or ""), "AppID": str(d.get("AppID") or "")} for d in data if isinstance(d, dict)]


def find_app_id(name_patterns: Iterable[str], apps: Optional[List[Dict[str, str]]] = None,
                exclude: Iterable[str] = (r"\bbeta\b", r"\bweb\b")) -> Optional[str]:
    """First Start-menu app whose Name or AppID matches a pattern and no
    exclude pattern (so 'WhatsApp Beta' / 'WhatsApp Web' PWAs aren't picked)."""
    apps = list_start_apps() if apps is None else apps
    exc = [re.compile(p, re.IGNORECASE) for p in exclude]
    # Patterns are tried in the order given (review L2): put the most
    # specific one (a Store package name) first, so a web-app shortcut that
    # merely shares the app's display name loses to the real app.
    for pat in name_patterns:
        r = re.compile(pat, re.IGNORECASE)
        for a in apps:
            app_id = a["AppID"]
            if "_crx_" in app_id.lower() or re.match(r"(?:msedge|chrome|brave|opera|vivaldi)\.", app_id, re.IGNORECASE):
                continue  # a browser's web-app shortcut, not the real app (D12)
            if (r.search(a["Name"]) or r.search(app_id)) and not any(x.search(a["Name"]) for x in exc):
                return app_id or None
    return None


def launch_command(app_id: str) -> list:
    return ["explorer.exe", f"shell:AppsFolder\\{app_id}"]
