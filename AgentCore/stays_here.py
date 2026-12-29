"""The patient-or-general gate (blueprint 3.7b): what may leave this PC, to an online AI, a look-up,
a search page or an online service. Every way out asks here, and tests/test_stays_here.py fails when
a file begins to use one of the usual network libraries and isn't on its list.

1. Where the words come from. Only what the person says to JARVIS may go out. The screen, a file, a
   message, a hospital record, a photo, JARVIS's lists, and anything whose origin isn't
   named stay here. This rule is a lookup and can't be wrong about a sentence; it is only as good as
   the word "said" that each way out writes itself.
2. What the person says stays too when it points at a patient. This part goes by words and names, so
   it can miss one ("rahul kidney failure", if no Rahul is on JARVIS's list). It can only
   hold back, never let anything through that rule 1 stops.

Nobody can talk it out of it: there is no "yes, send it anyway". Messages a person sends to a person
(WhatsApp, mail) are not its business; those are always asked about first.
"""
from __future__ import annotations

import re

from AgentCore.privacy_gateway import lexicon

SAID = "said"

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
    r"\b(?:my|our|this|that|these|those|his|her|your|another|which)\s+(?:[a-z]+\s+){0,2}patients?\b",
    rf"\b(?:his|her|their)\s+(?:{_KIND}\s+){{0,2}}(?:{_BODY}|{_ALSO})\b",
    rf"\b(?!(?:{_NOBODY})'s)[^\W\d_]+'s\s+(?:{_KIND}\s+){{0,2}}{_BODY}\b",
    r"\b(?:mareez|mariz|marij|rogi|rugi)\b|मरीज|मरीज़|रोगी|पेशेंट|রোগী|রুগী|পেশেন্ট",
    r"\b(?:mrn|uhid)\b\D{0,12}\d{3}|\b(?:patient|hospital|registration|reg|case|admission|ip|op)\s*(?:id|no\.?|number)\b\D{0,6}\d{3}",
    lexicon.RE_DOB.pattern.lower(),
    lexicon.RE_NATIONAL_ID.pattern)]
_NEXT_TO_MEDICINE = [re.compile(p) for p in (
    rf"\b(?:ward|cabin|cot|bay|room|token)[ -]*{_COUNT}\b", rf"\b{_ORDER} (?:bed|cabin|cubicle)\b",
    r"\b\d{1,3}\s*-?\s*(?:years?|yrs?|y|months?|weeks?|days?)\s*-?\s*(?:old\s+)?(?:[a-z]+\s+)?(?:male|female|man|woman|boy|girl|baby|child|lady|gentleman|infant)\b",
    r"\b\d{1,3}\s*(?:male|female|/\s*[mf])\b",
    r"\b(?:he|she|him|her|his|hers)\b|\b(?:the|this|that) (?:old |young |little )?(?:man|woman|lady|gentleman|chap|guy|boy|girl|baby|child)\b",
    r"\b(?:mr|mrs|ms|miss|master|smt|shri|sri|kumari|baby of)\.?\s+[^\W\d_]+",
    r"\bpt\.?\s+(?!(?:inr|test|value|time|ratio|and)\b)[^\W\d_]+",
    lexicon.RE_PHONE.pattern, lexicon.RE_EMAIL.pattern.lower(), r"\b[a-z]{2,4}[-/]?\d{5,9}\b")]

# "patient" means somebody, unless the words around it are general: "patient safety", "how to be patient",
# "approach to a patient with ascites". "patient rahul", "a patient named ...", "the patient has ..." are not.
_THINGS = set("monitor monitors information leaflet leaflets safety education care management portal positioning counselling counseling "
              "simulator simulators lifter lifters gown gowns bed beds rights satisfaction confidentiality experience autonomy "
              "compliance examination history movie film zero meaning definition quotes doctor department departments clinic clinics hospital "
              "hospitals services unit login".split())
_GOES_ON = {"", "with", "having", "undergoing", "during", "after", "before", "while", "when"}
_CALM = set("be being more very so am are stay not too is".split())


def _somebody(text: str) -> bool:
    text = re.sub(r"\b(?:in|out)[- ]?patient", "patient", text)
    if re.search(r"\bpatients?\b.*\b(?:named|called|name is|whose name)\b", text):
        return True
    for m in re.finditer(r"\bpatient('s)?\b", text):
        before = re.findall(r"[^\W\d_]+", text[:m.start()])[-1:]
        after = (re.findall(r"[^\W_]+", text[m.end():]) or [""])[0]
        if after in _THINGS or (not m.group(1) and (after in _GOES_ON or (before and before[0] in _CALM))):
            continue
        return True
    return False


def _medical(text: str) -> bool:
    return (any(weight >= lexicon.MEDIUM and term not in ("ward", "patient", "patients") for term, *_, weight in lexicon.clinical_matches(text))
            or re.search(rf"\b(?:{_BODY}|{_ALSO})\b", text) is not None)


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
    t = " ".join(str(text or "").lower().replace("’", "'").split())
    if not t:
        return ""
    if _somebody(t) or any(p.search(t) for p in _ALWAYS):
        return PATIENT
    medical = _medical(t)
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


def check(text: str, source: str) -> str:
    """The words, unchanged, if they may leave this PC; else StaysHere."""
    why = why_not(text, source)
    if why:
        raise StaysHere(why)
    return text
