"""The old background program (`daemon/`) ran commands without the audit trail, and
the installers started THAT at every login, not JARVIS. Removed 22 Dec 2026 with
the owner's yes."""
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_nothing_starts_or_imports_the_old_background_program():
    files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
    assert files and not [f for f in files if f.startswith("daemon/")]
    for f in files:
        if f.endswith((".py", ".ps1", ".sh", ".bat", ".service", ".plist", ".yml", ".yaml")) and f != "tests/test_one_way_in.py" \
                and (ROOT / f).exists():
            text = (ROOT / f).read_text(encoding="utf-8", errors="replace")
            assert not re.search(r"daemon\.cli|from daemon\b|import daemon\b|daemon\.(service|dispatcher|config)\b", text), f


def test_starting_with_windows_starts_jarvis_itself():
    text = (ROOT / "WakeService" / "service_installer.py").read_text(encoding="utf-8")
    assert "jarvis.py" in text and "--service" in text
