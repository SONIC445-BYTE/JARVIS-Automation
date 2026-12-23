"""Reads the TRACE lines of run.py --engine jarvis and counts what a person would meet.

  python tools/speech_eval/score.py trace.log
"""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))


def main(path: str) -> None:
    import jarvis
    from AgentCore import vocabulary
    from AgentCore.intent_router import IntentRouter
    listed, me = vocabulary.listen_for(), SimpleNamespace(_router=IntentRouter())
    rows = [json.loads(t[6:]) for t in Path(path).read_text(encoding="utf-8").splitlines() if t.startswith("TRACE|")]
    indian = {"ksp", "slp", "axb", "aup", "gka"}
    with mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        for r in rows:
            r["asks"] = bool(r["doubt"]) and jarvis.PersistentWakeService._words_matter(me, r["heard"])
    for part in ("tune", "test"):
        for who, those in (("indian", indian), ("all", {r["voice"] for r in rows})):
            here = [r for r in rows if r["part"] == part and r["voice"] in those]
            name = lambda r: r["item"].lower()  # noqa: E731
            plain = [r for r in here if re.search(rf"\b{re.escape(name(r))}\b", r["heard"])]
            rest = [r for r in here if r not in plain]
            offers = [r for r in rest if r["asks"] and name(r) in r["doubt"]["options"]]
            wrong = [r for r in rest if r["asks"] and name(r) not in r["doubt"]["options"]]
            print(f"{part:5} {who:6} n={len(here)} heard_at_once={len(plain)} question_has_it={len(offers)} "
                  f"right_first_choice={sum(r['doubt']['options'][0] == name(r) for r in offers)} question_without_it={len(wrong)} "
                  f"never_noticed={len(rest) - len(offers) - len(wrong)}")
        print("   not in the list:", sorted({r["item"] for r in rows if r["part"] == part and r["item"].lower() not in listed}))
    for part in ("ordinary", "ordinary_test"):
        here = [r for r in rows if r["part"] == part]
        asked = [r for r in here if r["asks"]]
        print(f"{part} n={len(here)} needless_questions={len(asked)}", sorted({(r['item'], r['doubt']['options'][0]) for r in asked})[:12])


if __name__ == "__main__":
    main(sys.argv[1])
