"""What does a hospital system record that bears on a discharge?

    python -m tools.hospital_survey

Reads (GET only) through AgentCore/hospital/fhir_reader.py from the system that
JARVIS_FHIR_BASE_URL names, and prints KINDS and COUNTS: which resources it
offers, which kinds of visit entries, which states. Only words that belong to a
code are printed: free text can hold anything, also a patient's name. Never a name,
a date, an ID or a diagnosis. Like the board it reads only a system marked as a TEST
system (JARVIS_FHIR_TEST_SYSTEM=1). Run it there before the discharge board is told
what an entry means: every hospital calls things differently.
"""
from __future__ import annotations

import re
import sys
from collections import Counter
from typing import Any, Dict, List


#: What could say something about a step of a discharge.
WANTED = ("Encounter", "MedicationRequest", "MedicationDispense", "ServiceRequest", "DiagnosticReport", "DocumentReference", "Composition",
          "Location", "Task", "Invoice", "Claim", "ClaimResponse", "Coverage", "Procedure", "Condition")


def kind(concept: Any) -> str:
    """The words of a code, "Discharge"; never what somebody typed."""
    concepts = [c for c in (concept if isinstance(concept, list) else [concept]) if isinstance(c, dict)]
    for c in concepts:
        codes = [g for g in c.get("coding", []) or [] if isinstance(g, dict) and g.get("code")]
        if any(g.get("system") for g in codes):  # one known code: then these are the names of that code
            return str(next((g["display"] for g in codes if g.get("display")), codes[0]["code"]))
    return "(free text)" if any(c.get("text") or c.get("coding") for c in concepts) else "(no kind)"


def word(code: Any) -> str:
    """A state is one word of FHIR's own, like "finished"."""
    return str(code) if code is None or re.fullmatch(r"[A-Za-z-]{1,30}", str(code)) else "(something else)"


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
        count: Dict[str, Any] = {"read": len(found), "status": Counter(word(f.get("status")) for f in found)}
        if what == "Encounter":
            count["kind"] = Counter(kind(f.get("type")) for f in found)
            count["is a whole stay"] = sum(not f.get("partOf") for f in found)
            count["stay without an end"] = sum(not f.get("partOf") and not (f.get("period") or {}).get("end") for f in found)
            count["class"] = Counter(word((f.get("class") or {}).get("code")) for f in found)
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
    from AgentCore.hospital.hospital_facts import NotATestSystem, must_be_a_test_system
    try:
        must_be_a_test_system()
        result = survey(ReadOnlyFHIRClient())
    except NotATestSystem:
        print("I look only at a hospital's test system. If this one is, set JARVIS_FHIR_TEST_SYSTEM=1.")
        return 1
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
