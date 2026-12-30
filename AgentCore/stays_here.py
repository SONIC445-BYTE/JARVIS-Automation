"""The patient-or-general gate (blueprint 3.7b): what may leave this PC, to an online AI, a look-up,
a search page or an online service. Every way out asks here, and tests/test_stays_here.py fails when
a file begins to use one of the usual network libraries and isn't on its list.

1. Where the words come from. Only what the person says to JARVIS may go out. The screen, a file, a
   message, a hospital record, a photo, JARVIS's lists, and anything whose origin isn't
   named stay here. This rule is a lookup and can't be wrong about a sentence; it is only as good as
   the word "said" that each way out writes itself.
2. What the person says stays too when it points at a patient: a bed, "my patient", "his potassium",
   age and sex next to medicine. And a sentence about health stays when it has a word that JARVIS
   doesn't know: that is how names are found ("rahul das dengue"), without a list of names. This part
   can miss somebody whose whole name is ordinary words. It can only hold back.

Nobody can talk it out of it: there is no "yes, send it anyway". Messages a person sends to a person
(WhatsApp, mail) are not its business; those are always asked about first.
"""
from __future__ import annotations

import functools
import gzip
import os
import re
from pathlib import Path

from AgentCore import clinical_fact_guard
from AgentCore.privacy_gateway import lexicon

SAID = "said"
_DATA = Path(__file__).resolve().parent / "privacy_gateway" / "data"

PATIENT = ("That sounds like it's about a patient, so it stays on this PC. Nothing was sent. "
           "You can ask again in general words, without the patient.")
FROM_HERE = "That comes from this PC, not from what you said, so it stays here. Nothing was sent."
LIST_UNREADABLE = "I can't check my patient list right now, so I didn't send that out."
SENTENCES = (PATIENT, FROM_HERE, LIST_UNREADABLE)


class StaysHere(Exception):
    """These words may not leave this PC. The text is what JARVIS says."""


# Next to a name these say something about a person's body: "rahul's potassium".
_BODY = (r"(?:x-?rays?|scans?|mri|ct|ecg|ekg|echo|biopsy|potassium|sodium|sugar|bp|blood (?:pressure|sugar|test|report|group|count)|"
         r"pulse|fever|ha?emoglobin|hb|creatinine|urea|urine|stool|sputum|platelets?|diagnosis|prescription|medicines?|medications?|"
         r"case sheet|wound|operation|surgery|discharge|admission|vitals|saturation|allergy|insulin|dialysis)")
# These also fit a company or a city; they count next to "his" and "her".
_ALSO = r"(?:reports?|results?|temperature|symptoms|pain|swelling|rash|dose|labs)"
_KIND = (r"(?:latest|last|first|new|old|morning|evening|current|daily|blood|lab|chest|head|back|knee|liver|kidney|brain|"
         r"heart|abdominal|stomach|left|right|high|low|post|pre|op|severe|severely|raised|abnormal|discharge)")
# "alzheimer's medication" is a disease, "today's sugar price" is nobody.
_NOBODY = ("what|that|it|there|here|who|where|when|how|let|today|yesterday|tomorrow|world|everyone|one|men|women|children|"
           "doctor|alzheimer|parkinson|crohn|cushing|addison|hodgkin|huntington|wilson|paget|raynaud|marfan|down|turner|"
           "bell|barrett|meniere|hashimoto|conn|ewing|burkitt|meckel|buerger|behcet|graves|kawasaki")

_ONES = "one two three four five six seven eight nine".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_WORDS = _ONES + ("ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()) + _TENS
_COUNT = rf"(?:\d{{1,4}}[a-z]?|(?:{'|'.join(_TENS)})[ -](?:{'|'.join(_ONES)})|{'|'.join(_WORDS)})"
_ORDER = r"(?:\d{1,3}(?:st|nd|rd|th)|first|second|third|fourth|fifth|sixth|seventh|eighth|ninth|tenth|corner|last)"
_NO = r"(?:no\.?|number|#)"
_SIZE = r"(?!\s*(?:by|x|feet|foot|ft|inch|seater|in|cm)\b)"

_ALWAYS = [re.compile(p) for p in (
    rf"\b(?:bed|cubicle|icu|hdu)[ -]*{_NO}?[ -]*{_COUNT}\b{_SIZE}",
    rf"\b(?:ward|cabin|cot|token)[ -]*{_NO}[ -]*{_COUNT}\b",
    rf"\b(?:{_COUNT} {_NO}|{_NO} ?{_COUNT}) (?:bed|cabin|cubicle)\b",
    r"\b(?:my|our|this|that|these|those|his|her|your|another|which)\s+(?:(?!an?\b|any\b|every\b|each\b)[a-z]+\s+){0,2}patients?\b",
    r"\bpatients?\s+(?:named|called|whose|id|no\.?|number|\d+|ka|ki|ke|ko|er)\b|\bpatients?\b.*\b(?:named|called|name is|whose name)\b",
    r"(?<!\ba )(?<!\bany )(?<!\beach )(?<!\bevery )\bpatient\s+(?:has|had|came|complains|needs|in|on|at|from)\b",
    rf"\b(?:his|her|their)\s+(?:{_KIND}\s+){{0,2}}(?:{_BODY}|{_ALSO})\b",
    rf"\b(?!(?:{_NOBODY})'s)[^\W\d_]+'s\s+(?:{_KIND}\s+){{0,2}}{_BODY}\b",
    r"\b(?:mareez|mariz|marij|rogi|rugi)\b|मरीज|मरीज़|रोगी|पेशेंट|রোগী|রুগী|পেশেন্ট",
    r"\b(?:mrn|uhid)\b\D{0,12}\d{3}|\b(?:patient|hospital|registration|reg|case|admission|ip|op)\s*(?:id|no\.?|number)\b\D{0,6}\d{3}",
    lexicon.RE_DOB.pattern.lower(),
    lexicon.RE_NATIONAL_ID.pattern)]
_NEXT_TO_MEDICINE = [re.compile(p) for p in (
    rf"\b(?:ward|cabin|cot|bay|room|token)[ -]*{_COUNT}\b", rf"\b{_ORDER} (?:bed|cabin|cubicle)\b",
    r"\b\d{1,3}\s*-?\s*(?:years?|yrs?|y|months?|weeks?|days?)\s*-?\s*(?:old\s+)?(?:[a-z]+\s+)?(?:male|female|man|woman|boy|girl|baby|child|lady|gentleman|infant)\b",
    r"\b\d{1,3}\s*(?:male|female|/\s*[mf])\b", r"\b(?:my|our) (?:ward|unit|opd|icu|hospital|clinic|department)\b",
    r"\b(?:man|woman|lady|gentleman|boy|girl|child|baby) from\b", r"\b\d{5}[ -]\d{5}\b",
    r"\b(?:he|she|him|her|his|hers)\b|\b(?:the|this|that) (?:old |young |little )?(?:man|woman|lady|gentleman|chap|guy|boy|girl|baby|child)\b",
    r"\b(?:mr|mrs|ms|miss|master|smt|shri|sri|kumari|baby of)\.?\s+[^\W\d_]+",
    r"\bpt\.?\s+(?!(?:inr|test|value|time|ratio|and)\b)[^\W\d_]+",
    lexicon.RE_PHONE.pattern, lexicon.RE_EMAIL.pattern.lower(), r"\b[a-z]{2,4}[-/]?\d{5,9}\b")]

# Illnesses and situations in everyday words; the guard's lexicon and JARVIS's word list bring the rest.
_ILLNESS = re.compile(r"\b(?:patients?|cancer|tumou?rs?|leuka?emia|lymphoma|hiv|aids|leprosy|tb|hepatitis|dengue|malaria|typhoid|cholera|covid|"
                      r"epilepsy|fits|dementia|schizophreni[ac]|depression|syphilis|gonorrh?oea|pregnan\w+|abortion|miscarriage|infertility|"
                      r"(?:kidney|renal|liver|heart|respiratory) (?:failure|attack|disease)|dialysis|chemotherapy|chemo|transplant|"
                      r"paralysis|unconscious|coma|overdose|poisoning|vomiting|diarrh?oea|hospitali[sz]ed|relapse|"
                      r"potassium|sodium|creatinine|x-?rays?|mri|ct scan|ecg|bp|hb|fever|urine|urea|sputum|platelets?|prescription|surgery|insulin|"
                      r"blood (?:pressure|sugar|test|report|group|count))\b")
# Christian, Muslim and Hindu names that are English words as well.
_NAMES_TOO = set("ram khan begum shah sheikh sheik jay joy john johnny bobby harry robin ruby rosy sally maria prince lucky honey "
                 "grace gill pal nag ray guru rocky dolly cherry sunny jewel frank jack bob rob peter don dawn lily daisy violet poppy "
                 "amber melody victor anand sagar krishna mira tony dimple paras pushkar sunder harsh veer hem hassan sham bharat kabir kalyani".split())
#: Words of JARVIS's illness, medicine and test lists that are mostly about something else ("iron man", "galaxy tablet").
_EVERYDAY = set("alt alum aluminium arrest aura benzene boil borax burn burns callus camphor capsule chromium cluttering corn cosmetics culture "
                "dressing echo falling feather fluid fluids ham helium homelessness hygiene iron labor labour lithium manganese map mercury mi "
                "moisturizer nitrogen oral pandas plague polyethylene polystyrene pt puffs shock silver tablet tablets temperature trance af im "
                "infant newborn pan po ns ft".split())
#: ... and what makes them count all the same: a figure, or the words around them. Also what is said about people, not about illnesses.
_SAID_OF_SOMEBODY = re.compile(
    r"\b(?:(?:burns?|temp|temperature|iron|map|fluids?|cr|creat|k|na|cl|ca|hb|plt|tlc|wbc|inr|rbs|cbg|spo ?2|sats|wt|weight|height|trop(?:onin)?|pulse|gcs)"
    r"\s*(?:is |of |was |at )?\d+|in (?:labou?r|shock|pain|casualty|emergency)|(?:an?|acute|old|had|with|post) mi|(?:echo|culture|trop\w*|hiv|smear|biopsy) "
    r"(?:report|result|positive|negative)|(?:tablets?|capsules?|syrup|dressing|injection|ointment|drops) (?:for|to|should)|"
    r"(?:which|what) (?:tablets?|syrup|injection|ointment)|creat|n?stemi|troponin|(?:broken|fractured|amputated|paraly[sz]ed|swollen|injured) \w+|"
    r"(?:stopped|not|isn.?t|cannot|can.?t|can not|unable to|trouble|difficulty) (?:breath\w+|walk\w*|eat\w*|swallow\w*|speak\w*|respond\w*|"
    r"pass\w*|sleep\w*|mov\w+|see\w*|hear\w*)|depressed|drinks? too much|drinking too much|delivery date|had twins|gave birth|newborn|baby of|"
    r"refer(?:red|ring)? .+ to|snake ?bite|(?:dog|cat|insect|scorpion) bite|bitten|raped?|molested|assaulted|chakkar|behosh|saans|"
    r"(?:ka|ki|er|ke) operation|operation (?:kab|kobe|kal))\b")
#: Hindi and Bengali script: words about health, and the small words of a general question.
_HEALTH_SCRIPT = clinical_fact_guard._script("बुखार|खांसी|खाँसी|दर्द|बीमार|तबीयत|तबियत|इलाज|दवा|खून|शुगर|जांच|जाँच|ऑपरेशन|उल्टी|डेंगू|मलेरिया|टाइफाइड|टीबी|कैंसर|एचआईवी|मधुमेह|गर्भ|रिपोर्ट|"
                            "জ্বর|কাশি|ব্যথা|অসুখ|অসুস্থ|ওষুধ|রক্ত|অপারেশন|বমি|ডেঙ্গু|ম্যালেরিয়া|টাইফয়েড|যক্ষ্মা|টিবি|ক্যান্সার|ডায়াবেটিস|সুগার|গর্ভ|রিপোর্ট|চিকিৎসা|" +
                                            clinical_fact_guard._SCRIPT_STRONG.pattern + "|" + clinical_fact_guard._SCRIPT_TERM.pattern)
_KNOWN_SCRIPT = set(clinical_fact_guard.script_text("के का की को में से है हैं क्या कैसे क्यों कब कितना कितनी कितने और या पर लिए लक्षण इलाज दवा दवाई कारण बचाव उपाय होता होती करें रोग बच्चों सामान्य "
                    "রোগের রোগ এর র কি কী কেন কীভাবে কত হয় হলে লক্ষণ চিকিৎসা ওষুধ কারণ প্রতিকার ও এবং জন্য করে করবেন শিশুদের স্বাভাবিক").split())
_SHORT = {"tb", "bp", "hb", "mri", "ct"}
#: Words that JARVIS has on no list are judged by how they are made. Two questions, two answers (review, 30 Dec 2026):
#: 1. Is it medical? A guess is enough, but "-gram", "-uria" and "-pathy" are villages and surnames as well (Jhargram, Baduria,
#:    Kathuria, Ganapathy): there a medical part must stand before it, or it is one slip away from a word on a health list.
#: 2. Can it be somebody's name? Then neither a guess nor the health list is enough ("sujan" is a swelling and a first name):
#:    only endings that no name has take a word out, and the shared ones after a beginning that no name has (_NO_NAME).
_NO_NAME = re.compile(r"\w{3,}(?:therapy|tensives?|scopy|ectomy|otomy|ology|ologists?|graphy|graph|itis|osis|algia|"
                      r"cillin|mycin|azole|olol|pril|sartan|statin|floxacin|cycline|dipine|tidine|zepam|gliptin|gliflozin)|"
                      r"(?:hyper|hypo(?!th)|thrombo|haemo|hemo(?:cyst|glob|sider)|leuko|leuco|lympho|erythro|endotox|euvol|eukal|cholangio|cholecysto|cardio|phono|electro|chromato|encephalo|neuro|axono|myelo|vitreo|retino|chorio|kerato|ophthalmo|nephro|hepato|gastro|entero|broncho|pneumo|angio|arterio|lipoprotein|osteo|spondylo|arthro|dermato|hystero|salpingo|uretero|urethro|cysto|immuno|gluco|glyco|amino|micro|macro|methaemo|methemo|poly(?:cyth|neuro|som))\w*(?:gram|uria|pathy|emia)")
_SHARED_ENDING = re.compile(r"\w{3,}(?:gram|uria|pathy|emia)")
_MEDICAL_WORD = re.compile(_NO_NAME.pattern + r"|\w{3,}a?emia|"
                           r"\w*(?:\w[a-np-z]o|scinti|lamina|plani|skia|o?esopha|electrophore|milli|centi|deci|micro)gram|"
                           r"\w*(?:\w[a-np-z]o|kinesi|napra|somni|toxi)pathy|"
                           r"\w*(?:in|os|ha?emat|phosphat|urat|hydrat|citrat|acet|on|acid|chol|oxal|yl|olig|poly|p[iy]|o[cx]t|nyct|calci|natri?|kali|magnes|"
                           r"citr|citric|chlorid|chlor|phil|plasm|phyr|xanthi?|bacteri?|cupri|lith|azot|ammoni?|myc|uric|lipi?d?|melit|melan|nitrit|cylindr|cyt|fung|vir|sial|"
                           r"saccharid|crystall|indican|strang|galact|f[ae]*cal|dys|sthen|ogen|phenol|pneumat|spermat|erythr|phosph|bacill|candid|pollaki(?:s|))uria")


@functools.lru_cache(maxsize=4)
def _known(version: str) -> frozenset:
    """Every word that is nobody's name: plain English, medicines, illnesses, tests, this state's places
    and well-known ones, and data/also_known.txt. Not the person's own words: those can be names."""
    from AgentCore import vocabulary
    words = set(gzip.decompress((_DATA / "plain_words.txt.gz").read_bytes()).decode().split()) - _NAMES_TOO
    for line in (_DATA / "also_known.txt").read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            words |= set(line.split())
    from AgentCore import clinical_fact_guard
    for term in [*lexicon.CLINICAL_TERMS, *clinical_fact_guard.lexicon_terms()]:
        words |= set(_split(term))
    words -= _NAMES_TOO
    state = os.environ.get("JARVIS_STATE", "West Bengal").strip().lower()
    for w in vocabulary.current()["words"]:
        if w["kind"] != "place" or w.get("known", 0) >= vocabulary.WELL_KNOWN_PLACE or w.get("state", "").lower() == state:
            words |= set(_split(w["word"].lower()))
    return frozenset(words - _NAMES_TOO)


@functools.lru_cache(maxsize=4)
def _health(version: str) -> frozenset:
    """Every word (up to six together) that makes a sentence one about health."""
    from AgentCore import clinical_fact_guard, vocabulary
    words = {w["word"].lower() for w in vocabulary.current()["words"] if w["kind"] in ("condition", "medicine")}
    words |= set(clinical_fact_guard.lexicon_terms())
    for line in (_DATA / "health_words.txt").read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            words |= set(line.split("|"))
    # "b12" and "t3" would leave a bare letter behind.
    return frozenset(" ".join(_split(w)) for w in words - _EVERYDAY if len(w) > 2 or w in _SHORT) - set("abcdefghijklmnopqrstuvwxyz") - {""}


@functools.lru_cache(maxsize=4)
def everyday_endings(version: str) -> frozenset:
    """Words that end like a medical one and are none, because JARVIS knows them: plain English ("anthology", "nostalgia") and
    places anywhere in India. What JARVIS knows beats what it guesses: they count as medical only when a health list has them."""
    from AgentCore import vocabulary
    words = set(gzip.decompress((_DATA / "plain_words.txt.gz").read_bytes()).decode().split())
    for w in vocabulary.current()["words"]:
        if w["kind"] == "place":
            words |= set(_split(w["word"].lower()))
    return frozenset(w for w in words if _MEDICAL_WORD.fullmatch(w) or _SHARED_ENDING.fullmatch(w)) - _health(version)


def _one_slip(a: str, b: str) -> bool:
    """One letter wrong, missing, too many, or two changed places: "protienuria"."""
    if a == b or abs(len(a) - len(b)) > 1:
        return a == b
    i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    if len(a) == len(b):
        return a[i + 1:] == b[i + 1:] or (a[i:i + 2] == b[i:i + 2][::-1] and a[i + 2:] == b[i + 2:])
    return a[i + 1:] == b[i:] if len(a) > len(b) else a[i:] == b[i + 1:]


@functools.lru_cache(maxsize=4)
def _shared_endings(version: str) -> tuple:
    return tuple(w for w in _health(version) if _SHARED_ENDING.fullmatch(w))


def _mistyped(word: str, version: str) -> bool:
    """A word on no list that is one slip away from a health word with one of the shared endings."""
    return bool(_SHARED_ENDING.fullmatch(word)) and word not in _known(version) and any(_one_slip(word, h) for h in _shared_endings(version))


def _split(text: str) -> list[str]:
    return re.findall(r"(?:[^\W\d_]|[\u0900-\u0DFF])+", re.sub(r"'s\b", "", re.sub(r"\bx[- ]?rays?\b", "scan", text)))


def _version() -> str:
    from AgentCore import vocabulary
    return str(vocabulary.current().get("version", ""))


def _medical(text: str, version: str) -> bool:
    """Is it about health? From JARVIS's own lists of illnesses, medicines and tests, and health_words.txt."""
    if (_ILLNESS.search(text) or _HEALTH_SCRIPT.search(clinical_fact_guard.without_everyday(text)) or clinical_fact_guard._SPECIFIC.search(text) or
            any(weight >= lexicon.MEDIUM and term != "ward" for term, *_, weight in lexicon.clinical_matches(text))):
        return True
    if _SAID_OF_SOMEBODY.search(text):
        return True
    words, health, everyday = _split(text), _health(version), everyday_endings(version)
    return (any(_MEDICAL_WORD.fullmatch(w) and w not in everyday for w in words) or
            any(w not in everyday and _mistyped(w, version) for w in words) or
            any(" ".join(words[i:i + n]) in health for n in range(1, 7) for i in range(len(words) - n + 1)))


#: Kalyani is a first name and a town with a university and a hospital.
_THE_TOWN = re.compile(r"\baiims kalyani\b|\bkalyani (?:aiims|university|town|station|expressway)\b")


def _somebody_unknown(text: str, version: str) -> bool:
    text, known, health = _THE_TOWN.sub(" ", text), _known(version), _health(version)
    return any(len(w) > 1 and w not in known and w not in _KNOWN_SCRIPT and not _HEALTH_SCRIPT.search(w) and not (w in health and _SHARED_ENDING.fullmatch(w)) and not _NO_NAME.fullmatch(w) and not _mistyped(w, version)
               for w in _split(text))


def _names() -> list[str]:
    """The people on JARVIS's own patient list."""
    from AgentCore.hospital import opd_queue
    if not opd_queue.folder().exists():
        return []
    return [" ".join(str(p["name"]).lower().split()) for p in opd_queue.OpdQueue().patients() if p.get("name")]


def why_not(text: str, source: str) -> str:
    """What JARVIS says when these words may not leave this PC, or ""."""
    if source != SAID:
        return FROM_HERE
    t = " ".join(clinical_fact_guard.script_text(str(text or "")).lower().replace("’", "'").split())
    if not t:
        return ""
    if any(p.search(t) for p in _ALWAYS):
        return PATIENT
    version = _version()
    medical = _medical(t, version)
    if medical and _somebody_unknown(t, version):
        return PATIENT
    medical = medical or re.search(rf"\b(?:{_BODY}|{_ALSO})\b", t) is not None
    if medical and any(p.search(t) for p in _NEXT_TO_MEDICINE):
        return PATIENT
    try:
        names = _names()
    except Exception as e:
        print(f"[StaysHere] patient list unreadable: {type(e).__name__}")
        return LIST_UNREADABLE
    words = set(re.findall(r"[^\W\d_]+", t))
    for name in names:
        # One word alone ("gita", "asha") is also a book or a singer.
        if (" " in name and re.search(rf"\b{re.escape(name)}\b", t)) or (medical and any(len(n) > 2 and n in words for n in name.split())):
            return PATIENT
    return ""


_RECORD = re.compile(r"patient(?:'s)? ?(?:name|id|no\.?|number|details|records?|profile|list|information|summary)\b|\b(?:uhid|mrn|crno|cr no)\b|"
                     r"\babha (?:no|number|id|address)|\bbed ?(?:no\.?|number|:)?[ -]*\d{1,4}\b|\b(?:ip|op|ipd|opd) ?(?:no\.?|number|id)\b|"
                     r"(?:मरीज़?|रोगी) का नाम|রোগীর নাম|রুগীর নাম", re.I)
_A_VALUE = re.compile(r"\b(?:creatinine|potassium|sodium|ha?emoglobin|hb|urea|platelets?|wbc|tlc|bilirubin|sgot|sgpt|crp|esr|hba1c|rbs|fbs|spo2|bp|pulse|k\+|na\+)\s*(?:is|was|of|[:=-])?\s*\d", re.I)
_AGE_AND_SEX = re.compile(r"\b\d{1,3} ?(?:y|yrs?|years?)?(?: old)? ?[/,]? ?(?:male|female)\b|\b\d{1,3} ?(?:y|yrs?|years?) ?[/,]? ?[mf]\b|\b\d{1,3} ?/ ?[mf]\b|\b[mf] ?/ ?\d{1,3}\b", re.I)
_LIKE_A_RECORD = re.compile(r"\b(discharge summary|case (?:sheet|record)|(?:date|time) of admission|admission date|admitted (?:on|under)|attending|consultant|ward|vitals|"
                            r"lab(?:oratory)? results?|chief complaints?|diagnosis|prescription|investigations?|blood group|next of kin|guardian|allerg(?:y|ies))\b", re.I)


def a_record(text: str) -> bool:
    """Do the words of a whole window look like a hospital record or a list of patients? One word that
    only stands there, a value or age with sex, or three words that a medical article has as well."""
    return bool(_RECORD.search(text) or _A_VALUE.search(text) or _AGE_AND_SEX.search(text)) or len({m.lower() for m in _LIKE_A_RECORD.findall(text)}) >= 3


def check(text: str, source: str) -> str:
    """The words, unchanged, if they may leave this PC; else StaysHere."""
    why = why_not(text, source)
    if why:
        raise StaysHere(why)
    return text
