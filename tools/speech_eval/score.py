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


_ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = {w: 20 + 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split())}
_UNITS = {"mg": "milligram", "milligrams": "milligram", "g": "gram", "grams": "gram", "gm": "gram", "ml": "millilitre", "milliliter": "millilitre"}


def plain(text: str) -> str:
    """"six hundred fifty milligram" and "650 mg" are the same note."""
    out, number = [], None
    for w in re.sub(r"(\d)([a-z])", r"\1 \2", (text or "").lower()).split() + [""]:
        value = _ONES.index(w) if w in _ONES else _TENS.get(w)
        if value is not None:
            number = (number or 0) + value
        elif w == "hundred" and number:
            number *= 100
        else:
            if number is not None:
                out.append(str(number))
                number = None
            out.append(_UNITS.get(w, w))
    return " ".join(out).strip()


def main(path: str) -> None:
    import jarvis
    from AgentCore.intent_router import IntentRouter
    from WakeService.second_ear import Doubt
    router = IntentRouter()
    from AgentCore.vocabulary import listen_for
    from WakeService import second_ear
    from WakeService.whisper_ear import once as one_copy
    from WakeService.whisper_ear import tidy
    every = listen_for()
    like = second_ear.SoundsLike(every)
    ways = ({n: [n] for n in every}, second_ear.only_by_sound(every))
    me = jarvis.PersistentWakeService.__new__(jarvis.PersistentWakeService)
    me._router, me._set_state = router, lambda state: None
    rows = [json.loads(t[6:]) for t in Path(path).read_text(encoding="utf-8").splitlines() if t.startswith("TRACE|")]

    us = lambda t: (t or "").replace("haemo", "hemo").replace("oedema", "edema")  # noqa: E731 (American spelling is no mistake)

    def ask_about(r):
        first = tidy(one_copy([second_ear.Word(*w) for w in r["words"]]))
        r["heard"] = " ".join(w.text for w in first)
        found = [second_ear._hidden(first, [[second_ear.Word(*w) for w in line] for line in lines], every, way, True) for lines, way in zip(r["guesses"], ways)]
        together = second_ear._together(found[0], found[1], first, every)
        return second_ear._question(first, second_ear._add_by_likeness(together, like.hidden(first, lambda w: w in r.get("made_up", ()))))

    def meet(r, right):
        """Plays the conversation with a person who picks the right name when it is offered, and says none when not."""
        d, asked = r["doubt"], []
        if "guesses" in r:  # judged by the rules as they are now, not as they were when it was heard
            unsure = ask_about(r)
        else:
            unsure = d and Doubt(d["before"], d["said"], d["after"], d["options"], d["sure"], [tuple(m) for m in d["more"]])

        def speak(text):
            asked.append(text)

        def listen(timeout=0, answer=False):
            if asked[-1].startswith("Then is it right as I heard it"):  # yes only if it is
                return "yes" if plain(us(asked[-1].split("'", 1)[1].rsplit("'", 1)[0])) == plain(us(r["item"] if r["part"] not in ("tune", "test") else f"type give {r['item']} today in notepad")) else "no"
            options = meet.now.options
            hit = [n for n, o in enumerate(options) if o in right]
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

    has = lambda name, text: re.search(rf"\b{re.escape(us(name))}\b", us(text)) is not None  # noqa: E731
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
                    n["note_exact"] += us(plain(note(text))) == us(plain(f"give {name} today"))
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
            print(f"NOTE {r['voice']} {'EXACT' if plain(note(text)) == plain(want) else 'wrong'} asked={len(asked)} | {want} | {note(text)}")
        here = [r for r in rows if r["part"] == "commands"]
        if here:
            from AgentCore import agent_loop

            def does(text):
                """What JARVIS would do with it, in one line."""
                out = []
                for step in agent_loop.split_steps(text or "") if agent_loop.is_multi_step(text or "") else [text or ""]:
                    got = router.classify(step)
                    i = got.extracted_entities.get("resolved_intent")
                    out.append((i.adapter, i.action, plain(i.message)) if i is not None else (got.extracted_entities.get("skill"), str({k: plain(v) for k, v in (router.skills.find(step)[1].groupdict() or {}).items() if v})) if got.handler == "skill" else
                               (got.handler, plain(re.sub(r"^(?:open|close) ", "", step))) if got.handler.startswith("action") else ("not understood",))
                return out
            with mock.patch("platform_adapters.start_apps.list_start_apps", return_value=[{"Name": n, "AppID": n} for n in ("Paint", "Word", "Excel", "Settings", "Task Manager")]):
                for who, those in (("indian", INDIAN), ("all", INDIAN | FRESH)):
                    them = [(r, meet(r, set())[0]) for r in here if r["voice"] in those]
                    good = [does(t) == does(r["item"]) for r, t in them]
                    print(f"commands {who} n={len(them)} done_as_meant={sum(good)}")
                wrong = sorted({(r["item"], r["heard"]) for (r, t), ok in zip(them, good) if not ok})
                print("commands wrong", *wrong, sep="\n    ")
        here = [r for r in rows if r["part"] == "answers"]
        if here:
            wrong = sorted({(r["item"], r["heard"]) for r in here if plain(r["heard"]) != plain(r["item"])})
            three = Doubt([], ["x"], [], ["a", "b", "c"])
            as_meant = sum((three.answer(r["heard"]), three.refused(r["heard"])) == (three.answer(r["item"]), three.refused(r["item"])) for r in here)
            print(f"answers n={len(here)} understood_as_meant={as_meant}", wrong[:12])


if __name__ == "__main__":
    main(sys.argv[1])
