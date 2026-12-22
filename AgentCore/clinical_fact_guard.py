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

Two kinds of signal:
  * STRONG question types that are clinical on their own (dose, dosage,
    mg/kg, antidote, contraindication, drug of choice, interaction);
  * WEAK question types (normal/reference range, treat/manage, side
    effects, first line, how much/how long, is <number> high) that count
    only when the sentence also has clinical context: a drug, lab, vital
    sign, condition or patient word.
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass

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

_WEAK = [
    ("normal_value", r"\bnormal\b|\breference range\b|\brange (of|for)\b|\bwhat should (the|my|his|her) \w+ be\b"),
    ("treatment", r"\btreat(s|ed|ing|ment)?\b|\bmanag(e|ement|ing)\b|\bfirst[- ]line\b|\bwhich drug\b|"
                  r"\bwhat (medicine|medication|drug|antibiotic|fluid)s?\b|\bwhat to give\b|\bhow (long|fast) (to|can|should)\b"),
    ("side_effect", r"\bside[- ]effects?\b|\badverse (effects?|reactions?)\b"),
    ("threshold", r"\bcut-?off\b|\bthreshold\b|\btarget\b|\bwhen (should|to|do) (i|we|you) (start|stop|give|transfuse)\b|"
                  r"\bat what\b.*\b(level|value)\b|\bwhat level\b|\bneeds?\b"),
    ("safety", r"\bis it safe\b|\bcan (i|we|you) (give|take|use|push|combine|mix)\b|\b(ok|okay|safe) with\b|"
               r"\bcan (pregnant|breastfeeding|lactating)\b|\b(take|give) .* with\b"),
    ("interpretation", r"\bis (a |an )?\w*\s*(of )?\d+(\.\d+)?( over \d+)?\b.*\b(high|low|normal|dangerous|a fever|ok|okay)\b|"
                       r"\bwhat does (a |an )?(high|low|raised|elevated)\b|\bmeans what\b|\bhow much\b"),
]

_CLINICAL_WORDS = set("""
bp blood pressure systolic diastolic pulse heart rate respiratory saturation spo2 oxygen temperature fever
haemoglobin hemoglobin hb platelets platelet wbc rbc creatinine urea potassium sodium calcium magnesium
glucose sugar hba1c insulin tsh t3 t4 bilirubin troponin inr ptt albumin lactate ph abg ecg gcs
child children kids kid baby newborn neonate infant pregnant pregnancy adult adults elderly patient patients
woman women man men
antibiotic antibiotics drug drugs medicine medicines medication tablet tablets injection fluid fluids ors
paracetamol acetaminophen ibuprofen aspirin clopidogrel warfarin heparin enoxaparin morphine tramadol
ondansetron metformin glimepiride amlodipine atenolol propranolol metoprolol losartan telmisartan enalapril
ramipril furosemide spironolactone digoxin amiodarone adrenaline epinephrine noradrenaline dopamine dobutamine
atropine phenytoin levetiracetam diazepam lorazepam midazolam ceftriaxone cefixime amoxicillin
azithromycin doxycycline ciprofloxacin metronidazole vancomycin meropenem gentamicin co-amoxiclav
methotrexate prednisolone dexamethasone hydrocortisone steroid steroids sertraline fluoxetine salbutamol
omeprazole pantoprazole ranitidine contrast
hypertension diabetes dka ketoacidosis dengue malaria typhoid tuberculosis tb pneumonia meningitis sepsis
uti asthma copd migraine epilepsy seizure seizures status epilepticus anaemia anemia anaphylaxis
hyperkalemia hyperkalaemia hypokalemia hyponatremia heart attack mi stroke burns burn snake bite
poisoning organophosphate dehydrated dehydration jaundice phototherapy transfuse transfusion
""".split())

_DRUG_SUFFIX = re.compile(
    r"\b\w+(cillin|mycin|micin|azole|olol|pril|sartan|statin|floxacin|cycline|prazole|dipine|tidine|"
    r"parin|mab|vir|caine|done|zepam|triptan|semide|thiazide)\b"
)
_PHRASES = ("blood pressure", "heart rate", "respiratory rate", "oxygen saturation", "status epilepticus",
            "heart attack", "snake bite")


@dataclass(frozen=True)
class GuardResult:
    refuse: bool
    category: str = ""
    message: str = ""


def _has_clinical_context(lower: str) -> bool:
    if any(p in lower for p in _PHRASES):
        return True
    words = set(re.findall(r"[a-z0-9][a-z0-9\-]*", lower))
    return bool(words & _CLINICAL_WORDS) or bool(_DRUG_SUFFIX.search(lower))


def reference() -> str:
    return os.environ.get("JARVIS_CLINICAL_REFERENCE", "").strip() or DEFAULT_REFERENCE


def check(text: str) -> GuardResult:
    lower = " ".join((text or "").lower().split())
    if not lower:
        return GuardResult(False)
    for category, pattern in _STRONG:
        if re.search(pattern, lower):
            return GuardResult(True, category, REFUSAL.format(reference=reference()))
    if _has_clinical_context(lower):
        for category, pattern in _WEAK:
            if re.search(pattern, lower):
                return GuardResult(True, category, REFUSAL.format(reference=reference()))
    return GuardResult(False)
