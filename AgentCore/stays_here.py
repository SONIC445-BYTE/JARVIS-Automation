"""The patient-or-general gate (blueprint 3.7b): what may leave this PC, to an online AI, a look-up,
a search page or an online service. Every way out asks here, and tests/test_stays_here.py fails when
a new way out doesn't.

1. Where the words come from. Only what the person says to JARVIS may go out. The screen, a file, a
   message, a hospital record, a photo, JARVIS's lists and memory, and anything whose origin isn't
   named stay here. This rule is a lookup and can't be wrong about a sentence.
2. What the person says stays too when it points at a patient. This part goes by words and names, so
   it can miss one ("search for rahul kidney failure", if no Rahul is on JARVIS's list). It can only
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


_FINDING = (r"(?:reports?|results?|x-?rays?|scans?|mri|ct|ecg|ekg|echo|biopsy|potassium|sodium|sugar|bp|"
            r"blood (?:pressure|sugar|test|report|group|count)|pulse|temperature|fever|ha?emoglobin|hb|creatinine|"
            r"urea|urine|stool|sputum|platelets?|diagnosis|prescription|medicines?|medications?|case sheet|wound|"
            r"operation|surgery|discharge|admission|vitals|saturation|labs|symptoms|swelling|rash|pain|allergy|insulin|dose)")
# "alzheimer's medication" is a disease, "today's report" is nobody.
_NOBODY = ("what|that|it|there|here|who|where|when|how|let|today|yesterday|tomorrow|world|everyone|one|men|women|children|"
           "doctor|alzheimer|parkinson|crohn|cushing|addison|hodgkin|huntington|wilson|paget|raynaud|marfan|down|turner|"
           "bell|barrett|meniere|hashimoto|conn|ewing|burkitt|meckel|buerger|behcet|graves|kawasaki")
_KIND = (r"(?:latest|last|first|new|old|morning|evening|current|daily|blood|lab|chest|head|back|knee|liver|kidney|brain|"
         r"heart|abdominal|stomach|left|right|high|low|post|pre|op|severe|severely|raised|abnormal|discharge)")
_COUNT = r"(?:\d{1,4}[a-z]?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|fifteen|twenty)"
_THING = (r"(?!\s+(?:monitors?|information|leaflets?|safety|education|care|management|portal|positioning|counsell?ing|"
          r"simulators?|lifters?|gowns?|beds?)\b)")

_ALWAYS = [re.compile(p) for p in (
    rf"\b(?:bed|ward|cubicle|cabin|icu|hdu|token (?:no\.?|number))\s*(?:no\.?|number|#)?\s*{_COUNT}\b(?!\s*(?:by|x|feet|foot|ft|inch|seater|in)\b)",
    rf"\b(?:my|our|this|that|the|his|her|your|another|which)\s+(?:[a-z]+\s+)?patients?\b{_THING}",
    r"(?<!\ba )(?<!\bany )(?<!\beach )(?<!\bevery )\bpatient(?:'s)?\s+(?:named|called|name|id|in|on|at|from|has|had|is|was|came|complains|needs|\d+)\b",
    rf"\b(?:his|her|their|(?!(?:{_NOBODY})'s)[^\W\d_]+'s)\s+(?:{_KIND}\s+){{0,2}}{_FINDING}\b",
    r"\b(?:patient|mareez|mariz|marij|rogi|rugi)\s+(?:ka|ki|ke|ko|er)\b",
    r"मरीज|मरीज़|रोगी|पेशेंट|রোগী|রুগী|পেশেন্ট",
    lexicon.RE_DOB.pattern.lower(),
    lexicon.RE_NATIONAL_ID.pattern)]
_NEXT_TO_MEDICINE = [re.compile(p) for p in (
    r"\b\d{1,3}\s*-?\s*(?:years?|yrs?|y|months?|weeks?|days?)\s*-?\s*(?:old\s+)?(?:[a-z]+\s+)?(?:male|female|man|woman|boy|girl|baby|child|lady|gentleman|infant)\b",
    r"\b(?:he|she|him|her|his|hers)\b|\b(?:the|this|that) (?:old |young |little )?(?:man|woman|lady|gentleman|chap|guy|boy|girl|baby|child)\b",
    r"\b(?:mr|mrs|ms|miss|master|smt|shri|sri|kumari|baby of)\.?\s+[^\W\d_]+",
    lexicon.RE_PHONE.pattern, lexicon.RE_EMAIL.pattern.lower(), r"\b[a-z]{2,4}[-/]?\d{5,9}\b")]


def _medical(text: str) -> bool:
    return (any(weight >= lexicon.MEDIUM for *_, weight in lexicon.clinical_matches(text))
            or re.search(rf"\b{_FINDING}\b", text) is not None)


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
    if any(p.search(t) for p in _ALWAYS):
        return PATIENT
    cued = lexicon.RE_PATIENT_ID_CUED.search(t)
    if cued and re.search(r"\d", cued.group(1)):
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
        if re.search(rf"\b{re.escape(name)}\b", t) or (medical and any(len(n) > 2 and n in words for n in name.split())):
            return PATIENT
    return ""


def check(text: str, source: str) -> str:
    """The words, unchanged, if they may leave this PC; else StaysHere."""
    why = why_not(text, source)
    if why:
        raise StaysHere(why)
    return text
