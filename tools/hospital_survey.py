"""What does a hospital system record that bears on a discharge?

    python -m tools.hospital_survey

Reads (GET only) through AgentCore/hospital/fhir_reader.py from the system that
JARVIS_FHIR_BASE_URL names, and prints KINDS and COUNTS: which resources it
offers, which kinds of visit entries, which states. Never a name, a date, an ID
or a diagnosis. Run this before the discharge board is told what an entry means:
every hospital calls things differently.
"""
from __future__ import annotations

import sys
from collections import Counter
from typing import Any, Dict, List

#: What could say something about a step of a discharge.
WANTED = ("Encounter", "MedicationRequest", "MedicationDispense", "ServiceRequest", "DiagnosticReport", "DocumentReference", "Composition",
          "Location", "Task", "Invoice", "Claim", "ClaimResponse", "Coverage", "Procedure", "Condition")


def kind(concept: Any) -> str:
    """The words of a code, not of a person: "Discharge", "Visit Note"."""
    for c in concept if isinstance(concept, list) else [concept]:
        for coding in (c or {}).get("coding", []) or []:
            if coding.get("display") or coding.get("code"):
                return coding.get("display") or coding["code"]
        if (c or {}).get("text"):
            return c["text"]
    return "(no kind)"


def survey(client, most: int = 500) -> Dict[str, Any]:
    offered = {r["type"]: sorted(p["name"] for p in r.get("searchParam", []) or [])
               for rest in client.capability().get("rest", []) or [] for r in rest.get("resource", []) or []}
    out: Dict[str, Any] = {"offered": {w: offered[w] for w in WANTED if w in offered}, "not offered": [w for w in WANTED if w not in offered]}
    for what in out["offered"]:
        try:
            found: List[Dict[str, Any]] = client.pages(what, {}, most)
        except Exception as e:  # one resource that can't be read must not end the survey
            out[what] = f"can't be read: {e}"
            continue
        count: Dict[str, Any] = {"read": len(found), "status": Counter(str(f.get("status")) for f in found)}
        if what == "Encounter":
            count["kind"] = Counter(kind(f.get("type")) for f in found)
            count["is a whole stay"] = sum(not f.get("partOf") for f in found)
            count["stay without an end"] = sum(not f.get("partOf") and not (f.get("period") or {}).get("end") for f in found)
            count["class"] = Counter((f.get("class") or {}).get("code", "?") for f in found)
            count["with a place"] = sum(bool(f.get("location")) for f in found)
            count["says where the patient went"] = sum(bool((f.get("hospitalization") or {}).get("dischargeDisposition")) for f in found)
        elif what == "Location":
            count["what is written"] = Counter(k for f in found for k in f)
            count["kind"] = Counter(kind(f.get("type")) for f in found)
        elif what in ("DiagnosticReport", "DocumentReference", "Composition", "Task", "ServiceRequest"):
            count["kind"] = Counter(kind(f.get("type") or f.get("code")) for f in found).most_common(12)
        count["belongs to a visit entry"] = sum(bool((f.get("encounter") or (f.get("context") if isinstance(f.get("context"), dict) else None))) for f in found)
        out[what] = {k: dict(v) if isinstance(v, Counter) else v for k, v in count.items()}
    return out


def main() -> int:
    from AgentCore.hospital.fhir_reader import NotConfigured, ReadFailed, ReadOnlyFHIRClient, RefusedRequest
    try:
        result = survey(ReadOnlyFHIRClient())
    except (NotConfigured, RefusedRequest, ReadFailed) as e:
        print(f"Can't look: {e}")
        return 1
    for name, value in result.items():
        print(f"{name}:")
        for k, v in value.items() if isinstance(value, dict) else [("", value)]:
            print(f"    {k}: {v}" if k else f"    {v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
