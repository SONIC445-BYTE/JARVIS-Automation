"""The document-reading scorer must not flatter an engine."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools" / "ocr_eval"))
from score import char_errors, critical_found, normalise  # noqa: E402

DOCS = json.loads((Path(__file__).resolve().parent.parent / "tools" / "ocr_eval" / "documents.json")
                  .read_text(encoding="utf-8"))["documents"]


def test_char_errors():
    assert char_errors("500 mg", "500  mg\n") == (0, 6)
    assert char_errors("500 mg", "800 mg") == (1, 6)
    assert char_errors("abc", "") == (3, 3)


T = ["Dose 500 mg daily"]


def one(read, want="500 mg", truth=T):
    return critical_found([[0, want]], truth, read)


def test_wrong_readings_are_never_right():
    # Every one of these was scored right before the review.
    for bad in ("Dose 5000 mg daily", "Dose 1,500 mg daily", "Dose 500O mg daily", "Dose l500 mg daily", "Dose 500 g daily",
                "Dose -500 mg daily", "Dose 500 faa. daily", "Dose 50 mg daily", "Dose 1500 mg daily", "Dose 1 500 mg daily", "Dose <500 mg daily", "Dose .500 mg daily", ""):
        assert one(bad) == (0, 1), bad
    assert one("Take 1/2 tablets now", "1 tablets", ["Take 1 tablets now"]) == (0, 1)
    assert one("S-Amlodipine tablets", "Amlodipine", ["Amlodipine tablets"]) == (0, 1)
    assert one("দিনে 3 বার", "৩ বার", ["দিনে ৩ বার"]) == (0, 1)


def test_right_readings_are_right():
    for good in ("Dose 500 mg daily", "dose  500 MG daily", "Dose. 500 mg, daily"):
        assert one(good) == (1, 1), good
    assert one("No.500 here", "500", ["No.500 here"]) == (1, 1)


def test_swapped_doses_and_one_bad_repeat_are_caught():
    truth, want = ["Aspirin 500 mg", "Metformin 250 mg"], [[0, "500 mg"], [1, "250 mg"]]
    assert critical_found(want, truth, "Aspirin 250 mg\nMetformin 500 mg") == (0, 2)
    assert critical_found([[0, "500 mg"], [1, "500 mg"]], ["Tablets 500 mg", "Contains 500 mg"],
                          "Tablets 500 mg\nContains 800 mg") == (1, 2)


def test_every_critical_item_is_in_its_document():
    assert len({d["id"] for d in DOCS}) == len(DOCS)
    for d in DOCS:
        ok, want = critical_found(d["critical"], d["lines"], "\n".join(d["lines"]))
        assert ok == want, d["id"]


def test_joiners_do_not_count_as_errors():
    assert normalise("র\u200d্য") == normalise("র্য")
