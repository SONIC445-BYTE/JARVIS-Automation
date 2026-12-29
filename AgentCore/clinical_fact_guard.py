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
    if _CLINICAL_UNITS.search(lower):
        return True
    return bool(re.search(r"\d", lower)) and check(lower).refuse
