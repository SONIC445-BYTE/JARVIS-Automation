"""Measure the clinical-fact ANSWER check on real output of the local model
(Planner row 27: measure before any claim).

Every question of evaluation set 3 (40 clinical, 30 ordinary) is sent to the
local model exactly the way JARVIS chat does it (LLMEngine.chat with
PromptTemplates.JARVIS_SYSTEM), with the question check switched OFF, so the
answer check is measured on its own. Each answer is split into sentences the
way the speaking path does, and check_answer is applied to each sentence.

Writes one JSON line per answer: model, question, label, answer, held,
held_sentence. Labelling which answers actually state a clinical quantity is
done afterwards, by a person, in a separate file; this script does not judge.

  python tools/measure_answer_check.py <model> <out.jsonl>
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from AgentCore.clinical_fact_guard import check_answer  # noqa: E402
from AgentCore.llm_engine import LLMEngine  # noqa: E402
from AgentCore.prompt_templates import PromptTemplates  # noqa: E402

SENTENCE = re.compile(r"(?<=[.!?])\s+")


def main(model: str, out: str) -> None:
    engine = LLMEngine(model=model)
    if not engine.is_available():
        raise SystemExit(f"model {model} not available")
    rows = [json.loads(l) for l in (ROOT / "AgentCore" / "clinical_guard_data" / "test_set3.jsonl")
            .read_text(encoding="utf-8").splitlines() if l.strip()]
    with open(out, "w", encoding="utf-8") as f:
        for r in rows:
            resp = engine.chat([{"role": "user", "content": r["text"]}], system=PromptTemplates.JARVIS_SYSTEM)
            sentences = [s for s in SENTENCE.split(resp.text or "") if s.strip()]
            held = next((s for s in sentences if check_answer(s)), "")
            f.write(json.dumps({"model": model, "question": r["text"], "clinical_fact": r["clinical_fact"],
                                "answer": resp.text, "held": bool(held), "held_sentence": held},
                               ensure_ascii=False) + "\n")
            print(f"{'HELD' if held else '    '} {'C' if r['clinical_fact'] else 'o'} {r['text'][:60]}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
