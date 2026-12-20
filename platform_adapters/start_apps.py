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


def list_start_apps(timeout: float = 15.0) -> List[Dict[str, str]]:
    """[] if not on Windows or the cmdlet is unavailable."""
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-Command", _SCRIPT],
                             capture_output=True, text=True, timeout=timeout).stdout.strip()
    except Exception:
        return []
    if not out:
        return []
    try:
        data = json.loads(out)
    except ValueError:
        return []
    if isinstance(data, dict):
        data = [data]
    return [{"Name": str(d.get("Name") or ""), "AppID": str(d.get("AppID") or "")} for d in data if isinstance(d, dict)]


def find_app_id(name_patterns: Iterable[str], apps: Optional[List[Dict[str, str]]] = None,
                exclude: Iterable[str] = (r"\bbeta\b", r"\bweb\b")) -> Optional[str]:
    """First Start-menu app whose Name or AppID matches a pattern and no
    exclude pattern (so 'WhatsApp Beta' / 'WhatsApp Web' PWAs aren't picked)."""
    apps = list_start_apps() if apps is None else apps
    inc = [re.compile(p, re.IGNORECASE) for p in name_patterns]
    exc = [re.compile(p, re.IGNORECASE) for p in exclude]
    for a in apps:
        hay = (a["Name"], a["AppID"])
        if "_crx_" in a["AppID"].lower():  # a Chrome/Edge web-app shortcut, not the real app (D12)
            continue
        if any(r.search(h) for r in inc for h in hay) and not any(r.search(a["Name"]) for r in exc):
            return a["AppID"] or None
    return None


def launch_command(app_id: str) -> str:
    return f'explorer.exe "shell:AppsFolder\\{app_id}"'
