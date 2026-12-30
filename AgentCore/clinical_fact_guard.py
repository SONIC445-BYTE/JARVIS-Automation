"""
Clinical-fact guard (owner decision, 22 Dec 2026, channel row 14).

JARVIS does not give clinical facts: normal values, doses, interactions,
side effects, treatments, thresholds. In the first recorded live run the
small local model said a normal blood pressure range is "70-130 mm Hg"
(D42). A fluent wrong number is exactly the failure this project exists
to prevent, and a caveat after the number does not undo it. So the
question is refused before any model sees it, the physician is pointed
to a reference, and a Boundary Ledger entry is written.

What this is NOT: a way to make the general model safe. It is a
deterministic question-type check with a measured miss rate (see
docs/clinical_fact_guard.md and AgentCore/clinical_guard_data/). It will
miss some clinical questions, especially colloquial ones, the same
structural limit Phase 0 measured for the Mode C detector. Never describe
it as complete coverage.

v2 (after v1 caught 1 of 30 questions written later, set 2): a question is
refused when it has
  * a STRONG question type that is clinical on its own (dose, mg/kg,
    antidote, contraindication, drug of choice, interaction), or
  * a SPECIFIC clinical term from the lexicon (a drug, a lab test, a
    condition): asking the general model anything about it is refused, or
  * an AMBIGUOUS term ("sugar", "pulse", "fever", "drug") together with a
    clinical question cue, a number, or a second clinical term.
Lexicon: AgentCore/clinical_guard_data/lexicon.txt.
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

DEFAULT_REFERENCE = "the National Formulary of India, your hospital's protocols, or a standard textbook"

REFUSAL = (
    "I don't give clinical facts like normal values, doses or treatments, because I can get them wrong. "
    "Please check {reference}."
)

_STRONG = [
    ("dose", r"\b(dose|doses|dosage|dosing|loading dose|maintenance dose)\b"),
    ("dose", r"\b\d+(\.\d+)?\s*(mg|mcg|µg|ml|units?|iu)\b|\bmg\s*/\s*kg\b|\bper kg\b"),
    ("dose", r"\bhow many (mg|milligrams?|units?|ml|tablets?)\b"),
    ("antidote", r"\bantidote\b"),
    ("contraindication", r"\bcontra-?indicat\w*\b"),
    ("drug_choice", r"\bdrug of choice\b"),
    ("interaction", r"\binteract(s|ion|ions)?\b"),
    ("infusion", r"\binfusion rate\b|\bdrip rate\b"),
]

# Question cues: what a clinical-fact question sounds like, in general terms.
_CUES = re.compile(
    r"\bnormal\b|\breference range\b|\b(upper|lower) limit\b|\brange\b|\btreat\w*\b|\bmanag\w*\b|\bcure\b|"
    r"\bfirst[- ]line\b|\bwhich\b|\bwhat (to|should|do|does|is|are|'s|s)\b|\bwhat now\b|\bshould\b|"
    r"\bside[- ]effects?\b|\badverse\b|\bcut-?off\b|\bthreshold\b|\btarget\b|\bschedule\b|\bprotocol\b|"
    r"\bhow (much|many|long|fast|often|quickly|soon|bad|high|low)\b|\b(safe|ok|okay|fine|bad|dangerous|worry|worried)\b|"
    r"\b(high|low|raised|elevated)\b|\b(give|take|have|use|start|stop|push|combine|mix|correct|lower|raise)\b|"
    r"\bmeans?\b|\btell me\b|\bbest\b|\bcan (i|we|you|a|an|she|he)\b|\bis (it|this|that)\b|\?"
)
_NUMBER = re.compile(r"\b\d+(\.\d+)?\b|\b(one|two|three|four|five|six|seven|eight|nine|ten|twenty|forty|fifty|sixty|"
                     r"seventy|eighty|ninety|hundred)\b")


_LEXICON = Path(__file__).resolve().parent / "clinical_guard_data" / "lexicon.txt"


def lexicon_terms() -> list:
    """Every term of the lexicon, for stays_here: these words are nobody's name."""
    lines = (x.strip().lstrip("~").lower() for x in _LEXICON.read_text(encoding="utf-8").splitlines())
    return [x for x in lines if x and not x.startswith("#")]


def _load_lexicon():
    path = _LEXICON
    specific, ambiguous = [], []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        (ambiguous if line.startswith("~") else specific).append(line.lstrip("~").lower())

    def compile_terms(terms):
        terms = sorted(set(terms), key=len, reverse=True)
        return re.compile(r"(?<![\w-])(" + "|".join(re.escape(t) for t in terms) + r")(?![\w-])")

    return compile_terms(specific), compile_terms(ambiguous)


_SPECIFIC, _AMBIGUOUS = _load_lexicon()
_DRUG_SUFFIX = re.compile(
    r"\b\w{3,}(cillin|mycin|micin|azole|olol|pril|sartan|statin|floxacin|cycline|prazole|dipine|tidine|"
    r"parin|mab|vir|caine|zepam|triptan|semide|thiazide|gliptin|gliflozin)\b"
)


# Hindi and Bengali script (30 Dec 2026: the phone app sends such questions to an online AI). \b is no use
# here, because Python takes the vowel signs for no letters, so these are pieces of words; an everyday
# word with such a piece in it ("डोज" in "बुलडोज़र") is in _SCRIPT_EVERYDAY.
# Like the word list above it is a measured help and not complete: a disease or medicine that isn't here passes.
def _script(pattern: str) -> re.Pattern:
    return re.compile(unicodedata.normalize("NFC", pattern))


_H = "\u0900-\u0963\u0971-\u097f"  # without digits and the full stop "।", which people write without a space
_MG = "मिलीग्राम|मिलिग्राम|माइक्रोग्राम|মিলিগ্রাম|মাইক্রোগ্রাম"
_SCRIPT_STRONG = _script(
    rf"खुराक|ख़ुराक|डोज|{_MG}|दुष्प्रभाव|साइड ?इफ़?े|एंटीडोट|"
    "ডোজ|পার্শ্ব ?প্রতিক্রিয়া|সাইড ?এফে|অ্যান্টিডোট|"
    "पैरासिटामोल|पेरासिटामोल|पैरासिटामॉल|एस्पिरिन|इंसुलिन|मेटफ़?ॉर्मिन|मेटफ़?ार्मिन|आ[इई]बुप्रोफ़?े|एंटीबायोटिक|स्टेरॉयड|"
    "প্যারাসিটামল|এসপিরিন|অ্যাসপিরিন|ইনসুলিন|মেটফরমিন|আইবুপ্রোফে|অ্যান্টিবায়োটিক|এন্টিবায়োটিক|স্টেরয়েড|"
    "सिलिन|माइसिन|मायसिन|प्राज़?ोल|न(?:ाइ|ि)डाज़?ोल|फ़?्लॉ?ो?क्सासिन|साइक्लिन|सार्टन|स्टैटिन|डिपिन|"
    "সিলিন|মাইসিন|প্রাজল|প্রাজোল|নিডাজল|ফ্লক্সাসিন|সাইক্লিন|সার্টান|স্ট্যাটিন|ডিপিন")
#: Everyday words with a medical piece inside ("published" has "cough"). They are taken out before the search,
#: so each frees only itself; an edge around the pieces would also free "blood cancer" written as one word.
_SCRIPT_EVERYDAY = _script(
    "প্রকাশি|সিলিন্ড|বিপিএল|সিআরপিএফ|(?<![\u0980-\u09e3])(?:বিরক্ত|নবমি)|রক্তকরবী|প্রে[সশ]ার ?কুকার|বুলডোজ|\\d ?টিবি(?= ?(?:হার্ড|স্টোরেজ|ডিস্ক|এসএসডি|মেমরি|মেমোরি))|"
    "सिलिन्ड|बीपीएल|बीपीओ|सीआरपीएफ|कब्ज़?[ाे]|पल्सर(?!े)|(?<![\u0900-\u0963])(?:विरक्त|हमदर्द)|बुलडोज़?|प्रेशर ?कुकर|\\d ?टीबी(?= ?(?:हार्ड|स्टोरेज|डिस्क|एसएसडी|मेमोरी|मेमरी))")
_SCRIPT_TERM = _script(
    "दर्द|रक्तचाप|ব্যথা|রক্তচাপ|बुखार|बुख़ार|ज्वर|खांसी|खाँसी|डेंगू|मलेरिया|टाइफ़?ाइड|टाइफ़?ॉयड|टीबी|तपेदिक|क्षय ?रोग|कैंसर|एचआईवी|मधुमेह|डायबिटीज|शुगर|"
    "ब्लड ?प्रेशर|बीपी|हीमोग्लोबिन|क्रिए?टिनिन|क्रिएटिनीन|पोटैशियम|पोटेशियम|सोडियम|कोलेस्ट्रॉल|निमोनिया|न्यूमोनिया|अस्थमा|"
    rf"(?<![{_H}])दमा(?![{_H}])|(?<![{_H}])दस्त(?![{_H}])|पीलिया|हेपेटाइटिस|मिर्गी|थायरा?ॉ?य?इ?ड|एनीमिया|संक्रमण|हृदय ?गति|हार्ट ?(?:रेट|अटैक)|दिल का दौरा|"
    "दवा|इलाज|गर्भ|प्रेग्नें|ओआरएस|एसजीपीटी|एसजीओटी|सीबीसी|ईएसआर|सीआरपी|टीएसएच|विटामिन|कैल्शियम|बिलीरुबिन|यूरिक ?एसिड|(?:सां|साँ)प के काट|कुत्ते के काट|"
    "एंटी-?वेनम|डायलिसिस|प्लेटलेट|खून|रक्त|इंजेक्शन|टीकाकरण|वैक्सीन|एलर्जी|उल्टी|कब्ज|सूजन|फ्रैक्चर|सर्जरी|लकवा|स्ट्रोक|दौरे पड़|सांस फूल|पथरी|बवासीर|"
    "खुजली|डिप्रेशन|अवसाद|कोविड|कोरोना|चिकनगुनिया|रेबीज|टिटनेस|टेटनस|ऑक्सीजन (?:लेवल|स्तर)|पल्स|नब्ज|एसिडिटी|अल्सर|गठिया|ज़?ुकाम|फ्लू|"
    "জ্বর|কাশি(?! ?(?:যাব|যাওয়ার|যেতে|বিশ্বনাথ))|ডেঙ্গু|ম্যালেরিয়া|টাইফয়েড|যক্ষ্মা|টিবি|ক্যান্সার|ক্যানসার|এইচআইভি|ডায়াবেটিস|সুগার|"
    "প্রে[সশ]ার|বিপি|হিমোগ্লোবিন|ক্রিয়েটিনিন|পটাশিয়াম|পটাসিয়াম|সোডিয়াম|কোলেস্টেরল|নিউমোনিয়া|হাঁপানি|অ্যাজমা|"
    "ডায়রিয়া|ডায়েরিয়া|জন্ডিস|হেপাটাইটিস|মৃগী|থাইরয়েড|অ্যানিমিয়া|রক্তাল্পতা|রক্তশূন্যতা|সংক্রমণ|হার্ট ?(?:রেট|অ্যাটাক)|হৃদস্পন্দন|হৃদরোগ|"
    "ওষুধ|ঔষধ|চিকিৎসা(?! ?বিজ্ঞান)|গর্ভ|ওআরএস|এসজিপিটি|এসজিওটি|সিবিসি|ইএসআর|সিআরপি|টিএসএইচ|ভিটামিন|ক্যালসিয়াম|বিলিরুবিন|ইউরিক ?অ্যাসিড|সাপে কা|সাপের কামড়|কুকুরে? কাম|"
    "অ্যান্টি-?ভেনম|ডায়ালিসিস|ডায়ালাইসিস|প্লেটলেট|রক্ত|ইনজেকশন|ইঞ্জেকশন|ভ্যাকসিন|অ্যালার্জি|এলার্জি|বমি|কোষ্ঠকাঠিন্য|ফ্র্যাকচার|সার্জারি|স্ট্রোক|খিঁচুনি|"
    "শ্বাসকষ্ট|প্রস্রাব|চুলকানি|ডিপ্রেশন|কোভিড|করোনা|চিকুনগুনিয়া|জলাতঙ্ক|ধনুষ্টঙ্কার|টিটেনাস|অক্সিজেন (?:লেভেল|মাত্রা)|পালস|অ্যাসিডিটি|গ্যাস্ট্রিক|আলসার|আর্থ্রাইটিস|সর্দি")
_SCRIPT_CUES = _script(
    r"\d|इलाज|उपचार|चिकित्सा|सामान्य|नॉर्मल|कितन|क्या|कैसे|कौन|कब|क्यों|दवा|मात्रा|स्तर|लक्षण|कारण|बचाव|बार|लें|दें|दूँ|दूं|करें|नाम|रेंज|मान|महीने|साथ|नुकसान|फ़?ायदे|कमी|खतरा|होने पर|\?|"
    "চিকিৎসা|স্বাভাবিক|নরমাল|কত|কি|কী|কেন|কোন|কখন|ওষুধ|ঔষধ|মাত্রা|লক্ষণ|কারণ|প্রতিকার|প্রতিরোধ|বার|দেব|দেওয়া|দিতে|খাব|নাম|রেঞ্জ|মান|মাস|একসঙ্গে|ক্ষতি|উপকার|হলে|বিপদ")
_SCRIPT_UNITS = _script(
    rf"{_MG}|\d\s*(?:मि\.? ?ग्रा|মি\.? ?গ্রা|एमजी|এমজি|यूनिट|ইউনিট|प्रतिशत|শতাংশ|फ़?ीसदी|मिमी ?पार|মিমি ?পার|मिमी ?एचजी|মিমি ?এইচজি|एमएमएचजी)|"
    r"(?:\d|एक|दो|तीन|चार|आधी|একটি|একটা|দুটি|দুটো|দুইটি|তিনটি|আধা|অর্ধেক)\s*(?:टैबलेट|टेबलेट|ট্যাবলেট|(?:गोली|गोलियाँ|गोलियां|বড়ি)(?=.*(?:दिन|रोज़?|बार|घंटे|দিন|রোজ|বার|ঘণ্টা|ঘন্টা)))")


def script_text(text: str) -> str:
    """One way of writing for letters with a dot below ("ड़", "য়"), and no invisible joiners."""
    return unicodedata.normalize("NFC", text or "").replace("\u200c", "").replace("\u200d", "")


def without_everyday(text: str) -> str:
    """For the search in script: the words that only sound medical are gone."""
    return _SCRIPT_EVERYDAY.sub(" ", script_text(text))


def _script_question(lower: str) -> bool:
    t = without_everyday(lower)
    return bool(_SCRIPT_STRONG.search(t) or _SCRIPT_UNITS.search(t) or (_SCRIPT_TERM.search(t) and _SCRIPT_CUES.search(t)))


@dataclass(frozen=True)
class GuardResult:
    refuse: bool
    category: str = ""
    message: str = ""


def reference() -> str:
    return os.environ.get("JARVIS_CLINICAL_REFERENCE", "").strip() or DEFAULT_REFERENCE


def check(text: str) -> GuardResult:
    lower = " ".join((text or "").lower().replace("’", "'").split())
    if not lower:
        return GuardResult(False)
    msg = REFUSAL.format(reference=reference())
    for category, pattern in _STRONG:
        if re.search(pattern, lower):
            return GuardResult(True, category, msg)
    if _SPECIFIC.search(lower) or _DRUG_SUFFIX.search(lower):
        return GuardResult(True, "clinical_term", msg)
    ambiguous = _AMBIGUOUS.findall(lower)
    if ambiguous and (_CUES.search(lower) or _NUMBER.search(lower) or len(set(ambiguous)) > 1):
        return GuardResult(True, "clinical_term_in_question", msg)
    if _script_question(lower):
        return GuardResult(True, "clinical_term_in_script", msg)
    return GuardResult(False)


# Second layer, on what the general model SAYS (defence in depth for the
# questions the first layer misses). A sentence is held back if it states a
# clinical quantity: a clinical unit, or a clinical term next to a number.
# Not measured on real model output yet; never rely on it alone.
_CLINICAL_UNITS = re.compile(
    r"\b\d+(\.\d+)?\s*(-|to|–)?\s*(\d+(\.\d+)?)?\s*(mm ?hg|mg|mcg|µg|g/dl|mg/dl|mmol|meq|iu|units?|bpm|"
    r"breaths|beats|ml/kg|mg/kg|mcg/kg|%)(?![a-z])",
)


def check_answer(sentence: str) -> bool:
    """True if this sentence of a model answer states a clinical fact."""
    lower = " ".join((sentence or "").lower().split())
    if not lower:
        return False
    if _CLINICAL_UNITS.search(lower) or _SCRIPT_UNITS.search(script_text(lower)):
        return True
    return bool(re.search(r"\d", lower)) and check(lower).refuse
