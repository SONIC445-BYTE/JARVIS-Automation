"""The file names come from the model's answer, so they are checked before writing."""
from unittest import mock

import pytest

from AgentCore.code_engine.engine import CodeEngine


@pytest.mark.parametrize("name", ["../outside.py", "a/../../outside.py", "/tmp/jarvis_outside.py", "C:\\jarvis_outside.py"])
def test_a_file_outside_the_practice_folder_is_not_written(name, tmp_path):
    engine = CodeEngine({"sandbox_root": str(tmp_path / "box"), "auto_write": True})
    engine.generator = mock.Mock()
    engine.generator.generate_code.return_value = f"### {name}\nprint(1)\n### ok.py\nprint(2)\n"
    result = engine.handle_command("write python", dry_run=False)
    written = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert [p.name for p in written if "outside" not in p.name] == ["ok.py"]
    from pathlib import Path
    box = Path(result["sandbox_path"]).resolve()
    assert all(p.resolve().is_relative_to(box) for p in written)
    assert not Path("/tmp/jarvis_outside.py").exists() and not Path("C:\\jarvis_outside.py").is_absolute() or \
        not Path("C:\\jarvis_outside.py").exists()
    if not name.startswith("C:"):  # on Linux "C:\x" is an ordinary file name
        assert f"Refused {name}" in result["patch_summary"]
