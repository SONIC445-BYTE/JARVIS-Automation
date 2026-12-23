"""Reads the TRACE lines of run.py --engine jarvis and counts what a person would meet,
using JARVIS's own code for the question and for understanding the sentence.

  python tools/speech_eval/score.py trace.log
"""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))
INDIAN = {"ksp", "slp", "axb", "aup", "gka"}
FRESH = {"aup", "gka", "slt", "bdl"}  # not used by tools/vocabulary/sounds_like.py


def main(path: str) -> None:
    import jarvis
    from AgentCore.intent_router import IntentRouter
    from WakeService.second_ear import Doubt
    router = IntentRouter()
    me = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    me._router, me._set_state = router, lambda state: None
    rows = [json.loads(t[6:]) for t in Path(path).read_text(encoding="utf-8").splitlines() if t.startswith("TRACE|")]

    def meet(r, names):
        """Plays the conversation with a person who picks the right name when it is offered, and says none when not."""
        d, asked = r["doubt"], []
        unsure = d and Doubt(d["before"], d["said"], d["after"], d["options"], d["sure"], [tuple(m) for m in d["more"]])

        def speak(text):
            asked.append(text)

        def listen(timeout=0):
            options = meet.now.options
            hit = [n for n, o in enumerate(options) if o in names]
            return "none" if not hit else "yes" if len(options) == 1 else ("one", "two", "three")[hit[0]]
        me._speak, me._stt, me._refused_names = speak, SimpleNamespace(listen_once=listen), ()
        question = Doubt.question

        def remember(self):
            meet.now = self
            return question(self)
        with mock.patch.object(Doubt, "question", remember), mock.patch.object(jarvis, "_ledger"):
            text = me._settle_names(r["heard"], unsure) if unsure else r["heard"]
        questions = [t for t in asked if t.startswith(("Did you say", "I'm not sure"))]
        return text, questions

    def note(text):
        got = router.classify(text or "").extracted_entities.get("resolved_intent")
        return got.message if got is not None and got.adapter == "text_editor" and got.action == "send_message" else None

    has = lambda name, text: re.search(rf"\\b{re.escape(name)}\\b", text or "") is not None  # noqa: E731
    with mock.patch("platform_adapters.availability.AvailabilityChecker.is_available", return_value=True):
        for part in ("tune", "test"):
            for who, those in (("indian", INDIAN), ("fresh", FRESH), ("all", INDIAN | FRESH)):
                n = dict(n=0, heard_at_once=0, right_after_asking=0, asked_without_it=0, never_noticed=0, note_has_it=0, note_exact=0)
                for r in rows:
                    if r["part"] != part or r["voice"] not in those:
                        continue
                    name = r["item"].lower()
                    text, asked = meet(r, {name})
                    once, now = has(name, r["heard"]), has(name, text)
                    n["n"] += 1
                    n["heard_at_once"] += once
                    n["right_after_asking"] += now and not once
                    n["asked_without_it"] += bool(asked) and not now
                    n["never_noticed"] += not asked and not once
                    n["note_has_it"] += has(name, note(text))
                    n["note_exact"] += note(text) == f"give {name} today"
                print(f"{part:5} {who:6} " + " ".join(f"{k}={v}" for k, v in n.items()))
        for part in ("ordinary", "ordinary_test"):
            here = [r for r in rows if r["part"] == part]
            asked = [r for r in here if meet(r, set())[1]]
            print(f"{part} n={len(here)} needless_questions={len(asked)}", sorted({(r["item"], r["doubt"]["options"][0]) for r in asked})[:12])
        listed = None
        for r in [r for r in rows if r["part"] == "notes"]:
            if listed is None:
                from AgentCore.vocabulary import listen_for
                listed = listen_for()
            names = {w for w in r["item"].split() if w in listed}
            text, asked = meet(r, names)
            want = r["item"].removeprefix("type ").removesuffix(" in notepad")
            print(f"NOTE {r['voice']} {'EXACT' if note(text) == want else 'wrong'} asked={len(asked)} | {want} | {note(text)}")
        here = [r for r in rows if r["part"] == "answers"]
        if here:
            wrong = sorted({(r["item"], r["heard"]) for r in here if r["heard"] != r["item"]})
            three = Doubt([], ["x"], [], ["a", "b", "c"])
            as_meant = sum((three.answer(r["heard"]), three.refused(r["heard"])) == (three.answer(r["item"]), three.refused(r["item"])) for r in here)
            print(f"answers n={len(here)} understood_as_meant={as_meant}", wrong[:12])


if __name__ == "__main__":
    main(sys.argv[1])
