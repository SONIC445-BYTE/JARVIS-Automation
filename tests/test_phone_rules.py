"""The phone app holds back the same sentences as the PC: one set of rules, two languages of code."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from AgentCore import clinical_fact_guard as facts
from AgentCore import stays_here as gate
from tests import test_stays_here as cases
from tools import phone_rules

ROOT = Path(__file__).resolve().parent.parent
MORE = """explain the cardiac cycle|quiz me on nephrotic syndrome|write a poem about rain|मेरा प्लान बनाओ|रोगी राहुल का पोटैशियम|डेंगू के लक्षण क्या हैं|ডেঙ্গুর লক্ষণ কী কী|রাহুল দাসের জ্বর কেন
what is the capital of assam|plan a trip to darjeeling for 3 people|dose of paracetamol for a child|normal potassium range|The normal range is 3.5-5.0 mmol/L.|It takes 20% longer.
what's the difference between osmosis and diffusion|side effects of amlodipine|my name is ayan and i like chess|India won by 5 wickets.|Give 500 mg twice a day.|x-ray physics|kalyani aiims fever clinic""".replace("\n", "|").split("|")


@pytest.fixture(scope="module")
def phone(tmp_path_factory):
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not here")
    phone_rules.main()

    def ask(sentences):
        code = ("require('./phone/web/rules.js');const g=require('./phone/web/gate.js');let s='';process.stdin.on('data',d=>s+=d).on('end',()=>"
                "process.stdout.write(JSON.stringify(JSON.parse(s).map(x=>[g.why(x),g.fact(x),g.saysFact(x)]))))")
        r = subprocess.run([node, "-e", code], input=json.dumps(sentences), capture_output=True, text=True, encoding="utf-8", cwd=ROOT, timeout=120)
        assert r.returncode == 0, r.stderr[-1500:]
        return json.loads(r.stdout)
    return ask


def test_both_sides_hold_back_the_same(phone, monkeypatch):
    monkeypatch.setattr(gate, "_names", lambda: [])  # the PC's own patient list isn't on the phone
    asked = cases.ABOUT_A_PATIENT + cases.GENERAL + MORE + [f"{p} has kidney failure" for p in cases.PEOPLE] + [f"flight with {p}" for p in cases.PEOPLE]
    for name in ("corpus.jsonl", "heldout.jsonl", "test_set3.jsonl"):
        for line in (ROOT / "AgentCore/clinical_guard_data" / name).read_text(encoding="utf-8").splitlines():
            asked.append(next(v for k, v in json.loads(line).items() if k in ("text", "q", "question", "utterance")))
    got = phone(asked)
    wrong = []
    for s, (why, fact, says) in zip(asked, got):
        want = ["patient" if gate.why_not(s, gate.SAID) else "", facts.check(s).refuse, facts.check_answer(s)]
        if want != [why, fact, says]:
            wrong.append((s, want, [why, fact, says]))
    print(f"{len(asked)} sentences")
    assert not wrong, wrong[:12]


def test_without_the_rules_nothing_goes_out():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not here")
    r = subprocess.run([node, "-e", "const g=require('./phone/web/gate.js');console.log(g.ready,g.why('hello'),g.fact('hello'))"], capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert r.stdout.split() == ["false", "patient", "true"], r.stderr
