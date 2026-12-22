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


def test_wrong_digit_or_longer_number_is_not_found():
    assert critical_found(["500"], "500 mg") == (1, 1)
    for bad in ("5000 mg", "1500 mg", "50 mg", "500.5 mg", "2.500"):
        assert critical_found(["500"], bad) == (0, 1), bad
    assert critical_found(["৫০০"], "৫০০০") == (0, 1)
    assert critical_found(["৩"], "3") == (0, 1)
    assert critical_found(["500", "500"], "500 only once") == (1, 2)


def test_every_critical_item_is_in_its_document():
    assert len({d["id"] for d in DOCS}) == len(DOCS)
    for d in DOCS:
        ok, want = critical_found(d["critical"], "\n".join(d["lines"]))
        assert ok == want, d["id"]


def test_joiners_do_not_count_as_errors():
    assert normalise("র\u200d্য") == normalise("র্য")
