"""What a hospital's system says about the steps of a discharge
(docs/STAGE2_DISCHARGE_DESIGN.md, part 2.2). Read only, and only from a TEST system.

Of the nine steps a system like OpenMRS knows three: that the patient may go (a
discharge entry), that the medicines ordered for home were given out (dispensings),
that the patient has left (the stay was closed). For the others there is no answer, and
no answer is never read as "not done", nor as "taken back".

Nothing about the patient is kept: a stay is known by its ID in that system, and what
comes back is a step, a time and a count. No name, no diagnosis, no medicine.
"""
from __future__ import annotations

import os
from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import wraps
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

WORDS_FILE = Path(__file__).with_name("openmrs_words.yaml")
#: So many entries of the last days are looked through for stays that are open.
MOST_ENTRIES, DAYS = 1000, 60
_NOT_MEANT = {"cancelled", "stopped", "entered-in-error", "draft"}
_WRONG = {"cancelled", "entered-in-error"}
#: FHIR's codes for giving out a part only (v3 ActPharmacySupplyType), and OpenMRS's words.
_PART = {"ffp", "ffps", "rfp", "rfps", "tfs", "partial fill", "first fill - part fill", "refill - part fill"}


class NotATestSystem(RuntimeError):
    """Nobody said that the connected system holds only test patients."""


@dataclass(frozen=True)
class Seen:
    """`done`: False only where the system shows that something is still missing, None
    where it gave no answer this time, or none that can be read. `at`: when, if the system says when. `first`: the
    earliest thing it rests on, which must be later than a "no" to count against it."""
    step: str
    done: Optional[bool]
    at: Optional[float] = None
    why: str = ""
    first: Optional[float] = None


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


def _understood(read: Callable) -> Callable:
    """A strange answer is a failed reading, not a fault in the middle of a sentence."""
    @wraps(read)
    def careful(*args, **kw):
        from AgentCore.hospital.fhir_reader import ReadFailed
        try:
            return read(*args, **kw)
        except (AttributeError, TypeError, KeyError, IndexError) as e:
            raise ReadFailed("its answer was not understood") from e
    return careful


def _amount(quantity: Any) -> Optional[float]:
    value = (quantity or {}).get("value")
    return float(value) if isinstance(value, (int, float)) else None


def _same_unit(a: Any, b: Any) -> bool:
    """A unit that isn't written is the same one: OpenMRS takes a dispensing without it.
    "tablets" is "tablet", and either the code or the word is enough."""
    names = [{str(q.get(k)).strip().lower().rstrip("s") for k in ("code", "unit") if q.get(k)} for q in (a or {}, b or {})]
    return not names[0] or not names[1] or bool(names[0] & names[1])


def _time(dispensing: Dict[str, Any]) -> Optional[float]:
    return when(dispensing.get("whenHandedOver")) or when(dispensing.get("whenPrepared"))


def _given(order: Dict[str, Any], dispensed: List[Dict[str, Any]]) -> Tuple[Optional[bool], List[Optional[float]]]:
    """Was all of it given out, and when? None: the amounts can't be compared (30 tablets
    ordered, 1 strip given), so nobody can tell from here."""
    mine = [d for d in dispensed if d.get("status") == "completed" and any(_id(r) == order["id"] for r in d.get("authorizingPrescription", []) or [])]
    names = lambda d: {str(n).strip().lower() for n in [(d.get("type") or {}).get("text"), *(c.get(k) for c in (d.get("type") or {}).get("coding", []) or [] for k in ("display", "code"))] if n}  # noqa: E731
    wanted = (order.get("dispenseRequest") or {}).get("quantity")
    ordered, amounts = _amount(wanted), [_amount(d.get("quantity")) for d in mine]
    whole: Optional[bool] = any(not names(d) & _PART for d in mine)
    if mine and ordered and all(a is not None for a in amounts):
        whole = sum(amounts) >= ordered if all(_same_unit(d.get("quantity"), wanted) for d in mine) else None
    return whole, [_time(d) for d in mine]


@_understood
def open_stays(client, now: datetime, most: int, words: Optional[Dict[str, List[str]]] = None) -> Tuple[List[str], bool]:
    """The in-patient stays that nobody closed, the longest first; and whether there may be more."""
    words = words or read_words()
    since = (now - timedelta(days=DAYS)).strftime("%Y-%m-%d")
    entries = [e for e in client.pages("Encounter", {"date": f"ge{since}", "_sort": "-date"}, MOST_ENTRIES) if e.get("status") not in _WRONG]
    admitted = {_id(e["partOf"]) for e in entries if e.get("partOf") and _is(e, words["admission"])}
    stays = [e for e in entries if not e.get("partOf") and e.get("id") in admitted and not (e.get("period") or {}).get("end")]
    stays.sort(key=lambda e: (_start(e) or 0, e["id"]))
    return [e["id"] for e in stays[:most]], len(stays) > most or len(entries) >= MOST_ENTRIES


@_understood
def facts(client, stay_id: str, now: datetime, words: Optional[Dict[str, List[str]]] = None, after: float = 0) -> List[Seen]:
    """What the system says about this stay. A step that isn't in the answer: it can't say.
    `after`: when somebody last said that the medicines were NOT given. What was given out
    again since then counts by itself; the old dispensings stay in the record."""
    from AgentCore.hospital.fhir_reader import ReadFailed
    words, present = words or read_words(), now.timestamp()
    stay = client.encounter(stay_id)
    patient = _id(stay.get("subject"))
    if stay.get("resourceType") != "Encounter" or not patient:
        raise ReadFailed("the stay was not understood")
    entries = [e for e in client.pages("Encounter", {"patient": patient}, MOST_ENTRIES) if _id(e.get("partOf")) == stay_id and e.get("status") not in _WRONG]
    out: List[Seen] = []

    past = lambda t: t is not None and t <= present + 60  # noqa: E731  (two clocks never agree to the second)
    came = max((_start(e) for e in entries if _is(e, words["admission"]) and past(_start(e))), default=0)
    # An earlier discharge, before the patient was admitted again, is over, and so are its medicines.
    discharges = [e for e in entries if _is(e, words["discharge"]) and past(_start(e)) and _start(e) > came]
    if discharges:
        at = min(max(_start(e) for e in discharges), present)
        out.append(Seen("may_go", True, at, "a discharge entry", at))
    end = when((stay.get("period") or {}).get("end"))
    if past(end):
        out.append(Seen("left", True, min(end, present), "the stay was closed", min(end, present)))

    # Only what was ordered in the discharge entry is for home; the ward's own orders say
    # nothing about it. No such order: the system can't say, and it isn't "nothing needed".
    home = {e["id"] for e in discharges}
    if home:
        orders = client.optional("MedicationRequest", {"patient": patient})
        mine = [o for o in orders or [] if _id(o.get("encounter")) in home and o.get("status") not in _NOT_MEANT]
        dispensed = client.optional("MedicationDispense", {"patient": patient}) if mine else []
        if orders is None or dispensed is None:
            out.append(Seen("medicines", None, why="no answer"))
        elif mine:
            given = [_given(o, dispensed) for o in mine]
            if after:
                again = [_given(o, [d for d in dispensed if (_time(d) or 0) > after]) for o in mine]
                given = again if all(whole for whole, _ in again) else given
            full = sum(whole is True for whole, _ in given)
            if any(whole is None for whole, _ in given) and all(whole is not False for whole, _ in given):
                out.append(Seen("medicines", None, why="the amounts can't be compared"))
            else:
                times = [t for _, ts in given for t in ts]
                known = full == len(mine) and times and all(times)
                out.append(Seen("medicines", full == len(mine), min(max(times), present) if known else None, f"{full} of {len(mine)} given out", min(times) if known else None))
    return out
