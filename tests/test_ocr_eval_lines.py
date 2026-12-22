"""Pieces of text from an engine must land on the right line: a dose on the
wrong drug's line is the most dangerous reading error there is."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "ocr_eval"))
from run import as_lines  # noqa: E402


def test_pieces_are_put_in_reading_order():
    pieces = [(300, 12, 380, 40, "500 mg"), (0, 60, 100, 88, "Cefixime"), (0, 10, 200, 42, "Paracetamol"),
              (300, 58, 380, 90, "200 mg")]
    assert as_lines(pieces) == "Paracetamol 500 mg\nCefixime 200 mg"


def test_a_tilted_line_stays_one_line():
    assert as_lines([(0, 10, 100, 40, "a"), (100, 18, 200, 48, "b"), (0, 50, 100, 80, "c")]) == "a b\nc"


def test_nothing_read_is_empty():
    assert as_lines([]) == ""
