"""
Discharge-summary validator, flag-only (Stage 1 item 2; plan: "claim-denial
prevention at the point of documentation", safe first form = flag only).

It reads what the hospital record holds for one stay (fhir_reader.Episode)
and lists what a discharge summary would be missing or get wrong. It never
fills in, corrects or writes anything: writing a corrected field is a
clinical write, gated by UNK-03' and T3 confirmation, and is not built.

FIELD LIST: DRAFT (channel row 22, Q10). Not yet reviewed by a physician or
a TPA. It is a starting list of fields a discharge summary for a claim
usually needs, not the list TPAs actually reject on. Some fields can't be
checked from FHIR structured data at all (follow-up advice, signature), and
the validator says so rather than guessing.

What it says out loud never contains patient details: no name, diagnosis,
medicine or date. Only which fields need attention.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional

from .fhir_reader import Episode

FIELD_LIST_STATUS = "DRAFT - not yet reviewed by a physician or TPA"

MISSING, INCONSISTENT, CHECK, CANT_CHECK, OK = "missing", "inconsistent", "check", "cannot check", "ok"


#: Each check's rule, so every flag says which rule it applied (Planner row
#: 28). DRAFT rules, not TPA rules, until reviewed.
RULES = {
    "patient identity": "D1: the record has a name and an identifier",
    "admission date": "D2: the stay has a start date",
    "discharge date": "D3: the stay has an end date, not before its start",
    "final diagnosis": "D4: a diagnosis is linked to this stay, coded in ICD-10",
    "procedures": "D5: procedures done in this stay are recorded",
    "treating doctor": "D6: a clinician is linked to this stay, with a registration number",
    "discharged to": "D7: where the patient went at discharge is recorded",
    "condition at discharge": "D8: the clinical condition at discharge (no structured field)",
    "discharge medicines": "D9: medicines prescribed in this stay are recorded",
    "follow-up advice": "D10: follow-up advice (no structured field)",
    "signature": "D11: signature (no structured field)",
}


@dataclass(frozen=True)
class Finding:
    field: str
    status: str
    detail: str = ""

    @property
    def rule(self) -> str:
        return RULES.get(self.field, "")


def _codings(resource):
    return [c for c in (resource.get("code") or {}).get("coding", []) or []]


def _is_icd10(coding) -> bool:
    system = (coding.get("system") or "").lower().replace("-", "")
    return "icd10" in system


def _when(value: str) -> Optional[datetime]:
    try:
        d = datetime.fromisoformat((value or "").replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def validate(ep: Episode) -> List[Finding]:
    out: List[Finding] = []
    p, enc = ep.patient or {}, ep.encounter or {}

    has_name = any((n.get("family") or n.get("given") or n.get("text")) for n in p.get("name", []) or [])
    has_id = any(i.get("value") for i in p.get("identifier", []) or [])
    out.append(Finding("patient identity", OK if has_name and has_id else MISSING,
                       "" if has_name and has_id else ("no name" if not has_name else "no identifier")))

    period = enc.get("period") or {}
    start, end = period.get("start", ""), period.get("end", "")
    out.append(Finding("admission date", OK if start else MISSING))
    if not end:
        out.append(Finding("discharge date", MISSING, "the stay has no end date (still admitted, or not closed)"))
    elif start and _when(start) and _when(end) and _when(end) < _when(start):
        out.append(Finding("discharge date", INCONSISTENT, "discharge is before admission"))
    elif start and not (_when(start) and _when(end)):
        out.append(Finding("discharge date", CHECK, "dates could not be read as dates"))
    else:
        out.append(Finding("discharge date", OK))

    unlinked = getattr(ep, "unlinked", {}) or {}
    if not ep.conditions and unlinked.get("conditions"):
        out.append(Finding("final diagnosis", CHECK, "the patient has diagnoses, but none is linked to this stay"))
    elif not ep.conditions:
        out.append(Finding("final diagnosis", MISSING, "no diagnosis recorded"))
    elif not any(_is_icd10(c) for cond in ep.conditions for c in _codings(cond)):
        out.append(Finding("final diagnosis", CHECK, "recorded, but without an ICD-10 code"))
    else:
        out.append(Finding("final diagnosis", OK))

    out.append(Finding("procedures", OK if ep.procedures else CHECK,
                       "" if ep.procedures else "none linked to this stay; fine if none were done"))

    if not ep.practitioners:
        out.append(Finding("treating doctor", MISSING, "no clinician linked to the stay"))
    elif not any(i.get("value") for pr in ep.practitioners for i in pr.get("identifier", []) or []):
        out.append(Finding("treating doctor", CHECK, "no registration number on the clinician's record"))
    else:
        out.append(Finding("treating doctor", OK))

    # dischargeDisposition is WHERE the patient went (home, transfer), not
    # their clinical condition (review). The clinical condition at discharge
    # has no standard structured field, so it is "cannot check".
    disposition = ((enc.get("hospitalization") or {}).get("dischargeDisposition") or {})
    out.append(Finding("discharged to", OK if (disposition.get("coding") or disposition.get("text")) else MISSING))
    out.append(Finding("condition at discharge", CANT_CHECK, "no standard structured field for it"))

    out.append(Finding("discharge medicines", OK if ep.medications else CHECK,
                       "" if ep.medications else "none linked to this stay; fine if none were prescribed"))

    out.append(Finding("follow-up advice", CANT_CHECK, "not in the record's structured data"))
    out.append(Finding("signature", CANT_CHECK, "not in the record's structured data"))
    return out


def spoken_summary(findings: List[Finding]) -> str:
    """Field names only, never patient details."""
    missing = [f.field for f in findings if f.status in (MISSING, INCONSISTENT)]
    check = [f.field for f in findings if f.status == CHECK]
    cant = [f.field for f in findings if f.status == CANT_CHECK]
    parts = []
    if missing:
        parts.append("Missing or wrong: " + ", ".join(missing) + ".")
    if check:
        parts.append("Worth checking: " + ", ".join(check) + ".")
    if not missing and not check:
        parts.append("Every field I can check from the record is there.")
    if cant:
        parts.append("I can't check " + " or ".join(cant) + " from the record.")
    parts.append("This is a draft checklist, not yet reviewed by a doctor or TPA. I haven't changed anything.")
    return " ".join(parts)
