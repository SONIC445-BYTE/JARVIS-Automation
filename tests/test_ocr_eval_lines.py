"""Pieces of text from an engine must land on the right line: a dose on the
wrong drug's line is the most dangerous reading error there is."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "ocr_eval"))
from run import as_lines, compare  # noqa: E402


def test_pieces_are_put_in_reading_order():
    pieces = [(300, 12, 380, 40, "500 mg"), (0, 60, 100, 88, "Cefixime"), (0, 10, 200, 42, "Paracetamol"),
              (300, 58, 380, 90, "200 mg")]
    assert as_lines(pieces) == "Paracetamol 500 mg\nCefixime 200 mg"


def test_a_tilted_line_stays_one_line():
    assert as_lines([(0, 10, 100, 40, "a"), (100, 18, 200, 48, "b"), (0, 50, 100, 80, "c")]) == "a b\nc"


def test_nothing_read_is_empty():
    assert as_lines([]) == ""


def test_right_value_in_other_digits_is_told_apart_from_a_wrong_value():
    from score import critical_found, same_digits
    lines, want = ["\u0926\u0935\u093e 500 mg", "1 litre"], [[0, "500 mg"], [1, "1 litre"]]

    def value(read):
        return critical_found([[i, same_digits(v)] for i, v in want], [same_digits(l) for l in lines], same_digits(read))[0]
    other_digits = "\u0926\u0935\u093e \u096b\u0966\u0966 mg\n\u0967 litre"
    assert critical_found(want, lines, other_digits)[0] == 0 and value(other_digits) == 2
    assert value("\u0926\u0935\u093e 500 mg\n7 litre") == 1
    assert value("\u0926\u0935\u093e 50 mg\n1 litre") == 1
    assert same_digits("\u09e9\u09e6 0-9") == "30 0-9"


def test_a_number_is_believed_only_when_both_readers_saw_it():
    doc = {"lines": ["মূল্য ১৮.৬০ টাকা", "ব্যাচ ৪৪৭১"]}
    got = compare(doc, "মূল্য ১৮.৬০ টাকা\nব্যাচ ৪৪৭১", "মূল্য 1860 টাকা\nব্যাচ 4471")
    assert got == {"real": 2, "believed": 1, "wrong": 0, "unseen": 0, "to_check": 1}
    assert compare(doc, "মূল্য 7 টাকা", "মূল্য 7 টাকা")["wrong"] == 1


def test_two_doses_swapped_by_both_readers_count_as_wrong():  # review D3
    doc = {"lines": ["Aspirin 75 mg", "Paracetamol 500 mg"]}
    swapped = "Aspirin 500 mg\nParacetamol 75 mg"
    got = compare(doc, swapped, swapped)
    assert (got["believed"], got["wrong"]) == (0, 2)


def test_a_number_neither_reader_saw_is_counted_apart():  # review D2
    got = compare({"lines": ["Aspirin 75 mg", "Batch 4471"]}, "Aspirin 75 mg", "Aspirin 75 mg")
    assert got["unseen"] == 1 and got["to_check"] == 0
