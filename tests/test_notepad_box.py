"""Text goes into Notepad's own box, never to whatever window is in front."""
import subprocess
import sys
import time
from unittest import mock

import pytest

from platform_adapters import notepad_box as nb

on_windows = pytest.mark.skipif(sys.platform != "win32", reason="opens the real Notepad")


def _find(windows, front, children=((90, "Edit"),)):
    with mock.patch.object(nb, "_windows", side_effect=lambda parent=0: list(children) if parent else windows), \
            mock.patch.object(nb, "_is_notepad", side_effect=lambda h: h < 50), mock.patch.object(nb, "_front", return_value=front):
        return nb.find()


@pytest.mark.parametrize("windows,front,children,ok", [
    ([(1, "Notepad")], 99, [(90, "Edit")], True),
    ([(1, "Notepad"), (2, "Notepad")], 2, [(90, "RichEditD2DPT")], True),
    ([(1, "Notepad"), (2, "Notepad")], 99, [(90, "Edit")], False),   # which one?
    ([(60, "Notepad")], 60, [(90, "Edit")], False),                  # another program calling itself Notepad
    ([(1, "Notepad")], 1, [(90, "Edit"), (91, "Edit")], False),
    ([(1, "Notepad")], 1, [], False), ([], 0, [], False),
])
def test_only_one_clear_box_is_used(windows, front, children, ok):
    box, problem = _find(windows, front, children)
    assert (box == 90 and not problem) if ok else (box is None and problem)


def test_away_from_windows_it_says_it_cannot():
    if sys.platform != "win32":
        assert nb.find()[0] is None


@on_windows
def test_the_real_notepad_takes_the_text_without_being_in_front():
    p = subprocess.Popen(["notepad.exe"])
    try:
        box = None
        for _ in range(60):
            time.sleep(0.5)
            box, problem = nb.find()
            if box:
                break
        assert box, problem
        assert nb.read(box) is not None
        assert nb.add_at_end(box, "bed 4 stable\r\n") and nb.add_at_end(box, "রোগী ভালো आराम करें\r\n")
        assert nb.read(box).split() == ["bed", "4", "stable", "রোগী", "ভালো", "आराम", "करें"]
    finally:
        p.kill()
