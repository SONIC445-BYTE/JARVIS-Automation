"""What a hospital's system says about the steps of a discharge
(docs/STAGE2_DISCHARGE_DESIGN.md, part 2.2). Read only, and only from a TEST system.

Of the nine steps a system like OpenMRS knows three: that the patient may go (a
discharge entry), that the medicines ordered for home were given out (dispensings),
that the patient has left (the stay was closed). For the others there is no answer, and
no answer is never read as "not done".

Nothing about the patient is kept: a stay is known by its ID in that system, and what
comes back is a step, a time and a count. No name, no diagnosis, no medicine.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

WORDS_FILE = Path(__file__).with_name("openmrs_words.yaml")
#: So many entries of the last days are looked through for stays that are open.
MOST_ENTRIES, DAYS = 1000, 60
_NOT_MEANT = {"cancelled", "stopped", "entered-in-error", "draft"}


class NotATestSystem(RuntimeError):
    """Nobody said that the connected system holds only test patients."""


@dataclass(frozen=True)
class Seen:
    """`done`: False only where the system shows that something is still missing.
    `at`: when, if the system says when."""
    step: str
    done: bool
    at: Optional[float] = None
    why: str = ""


def must_be_a_test_system() -> None:
    """Real patients on this board need a hospital's written permission and Ayan's decision (part 2.3)."""
    if os.environ.get("JARVIS_FHIR_TEST_SYSTEM", "").strip() != "1":
        raise NotATestSystem("not marked as a test system")


def read_words(path: Path = WORDS_FILE) -> Dict[str, List[str]]:
    import yaml
    words = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    for key in ("admission", "discharge"):
        if not words.get(key) or not all(isinstance(w, str) for w in words[key]):
            raise ValueError(f"{path.name}: '{key}' needs at least one kind of entry")
    return {k: [w.strip().lower() for w in v] for k, v in words.items()}


def kind(concept: Any) -> str:
    """The words of a code: "Discharge", "Visit Note"."""
    for c in concept if isinstance(concept, list) else [concept]:
        for coding in (c or {}).get("coding", []) or []:
            if coding.get("display") or coding.get("code"):
                return coding.get("display") or coding["code"]
        if (c or {}).get("text"):
            return c["text"]
    return ""


def when(said: Any) -> Optional[float]:
    """A FHIR time as seconds. A time without a zone is this PC's."""
    try:
        return datetime.fromisoformat(str(said or "").replace("Z", "+00:00")).timestamp()
    except (ValueError, OverflowError, OSError):
        return None


def _id(ref: Any) -> str:
    return str((ref or {}).get("reference", "")).split("/_history")[0].split("/")[-1]


def _is(entry: Dict[str, Any], words: List[str]) -> bool:
    """One entry can carry several codes, and not each has its words with it."""
    names = [n for t in entry.get("type", []) or [] for n in [t.get("text"), *(c.get(k) for c in t.get("coding", []) or [] for k in ("display", "code"))]]
    return any(str(n).strip().lower() in words for n in names if n)


def _start(entry: Dict[str, Any]) -> Optional[float]:
    return when((entry.get("period") or {}).get("start"))


def open_stays(client, now: datetime, most: int, words: Optional[Dict[str, List[str]]] = None) -> Tuple[List[str], bool]:
    """The in-patient stays that nobody closed, the longest first; and whether there may be more."""
    words = words or read_words()
    since = (now - timedelta(days=DAYS)).strftime("%Y-%m-%d")
    entries = client.pages("Encounter", {"date": f"ge{since}", "_sort": "-date"}, MOST_ENTRIES)
    admitted = {_id(e["partOf"]) for e in entries if e.get("partOf") and _is(e, words["admission"])}
    stays = [e for e in entries if not e.get("partOf") and e.get("id") in admitted and not (e.get("period") or {}).get("end")]
    stays.sort(key=lambda e: (_start(e) or 0, e["id"]))
    return [e["id"] for e in stays[:most]], len(stays) > most or len(entries) >= MOST_ENTRIES


def facts(client, stay_id: str, now: datetime, words: Optional[Dict[str, List[str]]] = None) -> List[Seen]:
    """What the system says about this stay. A step that isn't in the answer: it can't say."""
    from AgentCore.hospital.fhir_reader import ReadFailed
    words, present = words or read_words(), now.timestamp()
    stay = client.encounter(stay_id)
    patient = _id(stay.get("subject"))
    if stay.get("resourceType") != "Encounter" or not patient:
        raise ReadFailed("the stay was not understood")
    entries = [e for e in client.pages("Encounter", {"patient": patient}, MOST_ENTRIES) if _id(e.get("partOf")) == stay_id]
    out: List[Seen] = []

    past = lambda t: t is not None and t <= present + 60  # noqa: E731  (two clocks never agree to the second)
    discharges = [e for e in entries if _is(e, words["discharge"]) and past(_start(e))]
    back = [_start(e) for e in entries if _is(e, words["admission"]) and past(_start(e))]
    if discharges and max(back, default=0) > max(_start(e) for e in discharges):
        discharges = []  # admitted again after it
    if discharges:
        out.append(Seen("may_go", True, min(max(_start(e) for e in discharges), present), "a discharge entry"))
    end = when((stay.get("period") or {}).get("end"))
    if past(end):
        out.append(Seen("left", True, min(end, present), "the stay was closed"))

    # Only what was ordered in the discharge entry is for home; the ward's own orders say
    # nothing about it. No such order: the system can't say, and it isn't "nothing needed".
    home = {e["id"] for e in discharges}
    if home:
        orders = {o["id"] for o in client.optional("MedicationRequest", {"patient": patient}) or [] if _id(o.get("encounter")) in home and o.get("status") not in _NOT_MEANT}
        dispensed = client.optional("MedicationDispense", {"patient": patient}) if orders else None
        if dispensed is not None:  # a system that keeps no dispensings can't say
            given: Dict[str, Optional[float]] = {}
            for d in dispensed:
                if d.get("status") == "completed":
                    for ref in d.get("authorizingPrescription", []) or []:
                        given[_id(ref)] = when(d.get("whenHandedOver")) or when(d.get("whenPrepared"))
            done = orders & set(given)
            times = [given[o] for o in done if given[o]]
            whole = done == orders
            out.append(Seen("medicines", whole, min(max(times), present) if whole and times else None, f"{len(done)} of {len(orders)} given out"))
    return out
