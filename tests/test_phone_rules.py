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
# Hindi and Bengali script: questions for a medical fact, others, sentences of an answer with one, others
ASKS = """पैरासिटामोल की खुराक क्या है|डेंगू का इलाज क्या है|প্যারাসিটামলের ডোজ কত|স্বাভাবিক রক্তচাপ কত|टाइफाइड की दवा कौन सी है|एमोक्सिसिलिन दिन में कितनी बार|সিপ্রোফ্লক্সাসিন কখন খাব|নরমাল হিমোগ্লোবিন কত|ডায়াবেটিসের ওষুধ কী|दस्त का उपचार बताओ क्या करें|मेट्रोनिडाजोल के दुष्प्रभाव|मेट्रोनिडाज़ोल कब दें|সুগার কত হলে স্বাভাবিক|ब्लड प्रेशर कितना होना चाहिए""".split("|")
OTHER = """मेरा प्लान बनाओ|बुलडोज़र क्या होता है|यह दस्तावेज कैसे पढ़ें|जबरदस्त कविता लिखो|मुकदमा क्या होता है|আমি গ্রামে যাই ৫ দিন|বুলডোজার কীভাবে চলে|কাশি যাব কীভাবে|भूमि ग्रामीण इलाके में कितनी है|भारत की राजधानी क्या है|রবীন্দ্রনাথ কে ছিলেন|একটা কবিতা লেখো|कितने बजे हैं|आलू की सब्जी कैसे बनाएं|পদার্থবিদ্যা কী|मुझे 2 गोली मारने वाली फिल्म बताओ|বড় হতে কত দিন লাগে|यूनिट टेस्ट क्या है|সূর্য কত বড়|গ্যাস সিলিন্ডার কীভাবে বুক করব|বিপিএল কোন দল জিতেছে|बीपीएल कार्ड कैसे बनवाएं|जमीन पर कब्जा कैसे हटाएं|ज़मीन पर कब्ज़ा कैसे हटाएं|बजाज पल्सर की कीमत क्या है|1 टीबी हार्ड डिस्क कितने की है|বিরক্ত হলে কী করব|सीआरपीएफ में भर्ती कैसे होते हैं|বইটি ১৯১০ সালে প্রকাশিত হয়।|নবমিতা নামের মানে কী""".split("|")
STATES = """প্যারাসিটামল ৫০০ মিগ্রা দিনে তিনবার।|पैरासिटामोल 500 मिलीग्राम दिन में तीन बार।|दो गोली दिन में तीन बार|সকালে একটি ট্যাবলেট|सामान्य रक्तचाप 120/80 है|৫০০ মি. গ্রা. দিন|স্বাভাবিক অক্সিজেন ৯৫ শতাংশ""".split("|")
QUIET = """भारत को 1947 में आज़ादी मिली|আমি ২০ বছর গ্রামে ছিলাম|हृदय खून पंप करता है|হৃৎপিণ্ড রক্ত পাম্প করে|পৃথিবীর বয়স ৪৫০ কোটি বছর""".split("|")

# about a patient, with a health word at the end of a longer word, right behind "।" or a digit, or followed by a word that also fits a journey
PATIENTS = """রাহুলের কাশি যাচ্ছে না|রিনা দাসের কাশি থেকে ঘুম হয় না|রাহুল দাসের কালাজ্বর হয়েছে|রিনা দাসের বাতজ্বর|রিনা দাস।জ্বর তিন দিন|सुनीता देवी।बुखार तीन दिन से|রাহুল দাসের ১০২জ্বর|राहुल दास का ब्लडशुगर ज्यादा है|राहुल दास का ब्लडकैंसर|রাহুল দাসের শুকনোকাশি|राहुल का हीमोग्लोबिन कम है|রাহুলের কোলেস্টেরল বেশি|राहुल दास को अस्थमा और कब्ज है|सुनीता देवी का ब्लड प्रेशर कुछ कम है|রিনা দাসের বিপিও বেশি|राहुल दास का पल्सरेट 40 है|সুমনবমি করছে|রবিরক্ত দিয়েছে""".split("|")
OLD_WORDS = """बुखार|खांसी|खाँसी|दर्द|बीमार|तबीयत|तबियत|इलाज|दवा|खून|शुगर|जांच|जाँच|ऑपरेशन|उल्टी|डेंगू|मलेरिया|टाइफाइड|टीबी|कैंसर|एचआईवी|मधुमेह|गर्भ|रिपोर्ट|জ্বর|কাশি|ব্যথা|অসুখ|অসুস্থ|ওষুধ|রক্ত|অপারেশন|বমি|ডেঙ্গু|ম্যালেরিয়া|টাইফয়েড|যক্ষ্মা|টিবি|ক্যান্সার|ডায়াবেটিস|সুগার|গর্ভ|রিপোর্ট|চিকিৎসা""".split("|")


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
    asked = cases.ABOUT_A_PATIENT + cases.GENERAL + MORE + ASKS + OTHER + STATES + QUIET + PATIENTS + [f"{p} has kidney failure" for p in cases.PEOPLE] + [f"flight with {p}" for p in cases.PEOPLE]
    for name in ("corpus.jsonl", "heldout.jsonl", "test_set3.jsonl", "script_set4.jsonl", "script_set5.jsonl"):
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


def test_medical_facts_in_hindi_and_bengali_script():
    assert not [s for s in ASKS if not facts.check(s).refuse] and not [s for s in OTHER if facts.check(s).refuse]
    assert not [s for s in STATES if not facts.check_answer(s)] and not [s for s in QUIET if facts.check_answer(s)]
    # pieces of everyday words make nobody a patient either
    assert [s for s in OTHER if gate._HEALTH_SCRIPT.search(facts.without_everyday(s))] == [s for s in OTHER if "কাশি যা" in s] and gate._HEALTH_SCRIPT.search("মাথাব্যথা") and gate._HEALTH_SCRIPT.search("सिरदर्द")
    # one letter, two ways to write it (with its dot as a part of it, or behind it)
    assert facts.check("मेट्रोनिडा\u095bोल कब दें").refuse and facts.check("ডা\u09dfাবেটিসের ওষুধ কী").refuse and facts.check("ডা\u09af\u09bcাবেটিসের ওষুধ কী").refuse
    assert gate.why_not("राहुल का हीमोग्लोबिन कम है", gate.SAID) and gate.why_not("রাহুলের টাইফ\u09dfেড হয়েছে", gate.SAID)


def test_patients_in_hindi_and_bengali_script_stay_here():
    assert not [s for s in PATIENTS if not gate.why_not(s, gate.SAID)]
    # each health word also right behind a full stop, a digit or another word
    for lead in ("सुनीता देवी।", "রিনা দাস।", "রিনা দাস ১০২", "সুনীতা দেবী শুকনো"):
        assert not [w for w in OLD_WORDS if not gate.why_not(lead + w, gate.SAID)], lead


def test_the_measured_share_in_script_does_not_fall():
    """Set 5 was written after the words (docs/clinical_fact_guard.md): not everything is caught, and nothing ordinary is."""
    rows = [json.loads(x) for x in (ROOT / "AgentCore/clinical_guard_data/script_set5.jsonl").read_text(encoding="utf-8").splitlines()]
    held = [r["clinical_fact"] for r in rows if facts.check(r["text"]).refuse]
    assert len(rows) == 70 and sum(held) >= 13 and all(held)


def test_a_part_of_the_rules_is_no_rules():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not here")
    phone_rules.main()
    code = ("require('./phone/web/rules.js');const all=JarvisRules,p=require.resolve('./phone/web/gate.js');const bad=Object.keys(all).filter(k=>{globalThis.JarvisRules={...all};delete globalThis.JarvisRules[k];"
            "delete require.cache[p];const g=require(p);return g.ready||g.why('hello')!=='patient'});console.log(Object.keys(all).length,bad.join())")
    r = subprocess.run([node, "-e", code], capture_output=True, text=True, cwd=ROOT, timeout=60)
    assert int(r.stdout.split()[0]) > 20 and len(r.stdout.split()) == 1, r.stdout + r.stderr[-500:]
