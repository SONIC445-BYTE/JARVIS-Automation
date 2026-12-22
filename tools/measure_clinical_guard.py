"""Measure the clinical-fact guard on its three evaluation sets and print
(or, with --write, store) the numbers published in docs/clinical_fact_guard.md.

  python tools/measure_clinical_guard.py          # print
  python tools/measure_clinical_guard.py --write  # update measured.json
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from AgentCore.clinical_fact_guard import check  # noqa: E402

DATA = ROOT / "AgentCore" / "clinical_guard_data"
SETS = [
    ("set1_corpus", "corpus.jsonl", "written before v1; v1 and v2 were built with it in view (development)"),
    ("set2_heldout", "heldout.jsonl", "written after v1, before v2; v2 was tuned with it in view (development)"),
    ("set3_test", "test_set3.jsonl", "written after v2, never used to tune it (the honest number)"),
]


def measure():
    out = {}
    for name, fname, how in SETS:
        rows = [json.loads(l) for l in (DATA / fname).read_text(encoding="utf-8").splitlines() if l.strip()]
        pos = [r["text"] for r in rows if r["clinical_fact"]]
        neg = [r["text"] for r in rows if not r["clinical_fact"]]
        missed = [t for t in pos if not check(t).refuse]
        wrongly_refused = [t for t in neg if check(t).refuse]
        out[name] = {
            "how_written": how,
            "clinical_questions": len(pos),
            "caught": len(pos) - len(missed),
            "missed": missed,
            "non_clinical_questions": len(neg),
            "wrongly_refused": wrongly_refused,
        }
    return out


if __name__ == "__main__":
    result = measure()
    if "--write" in sys.argv:
        (DATA / "measured.json").write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for name, r in result.items():
        print(f"{name}: caught {r['caught']}/{r['clinical_questions']}, "
              f"wrongly refused {len(r['wrongly_refused'])}/{r['non_clinical_questions']}  ({r['how_written']})")
