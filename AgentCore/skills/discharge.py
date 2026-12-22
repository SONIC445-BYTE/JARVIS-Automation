"""
"Check the discharge summary for <full name>" / "... for patient ID <id>":
reads the patient's latest stay from the connected hospital system (read
only) and says which fields a discharge summary would be missing. Flag only;
it changes nothing.

Out loud it never repeats the patient's name or any clinical detail. It does
say the last four characters of the record's ID, so the person can tell
whether it read the right patient (review F-2). The name must match a
patient's FULL name exactly; a partial or shared name stops with a request
for the patient ID. Every attempt, read or failed, is in the audit trail.
"""
from __future__ import annotations

from typing import Callable, List, Optional

from .base import Skill, SkillResult, audit_skill


def _id_tail(patient) -> str:
    ids = [i.get("value", "") for i in patient.get("identifier", []) or [] if i.get("value")]
    return ids[0][-4:] if ids else ""


def check_discharge(name: str = "", client_factory: Optional[Callable] = None, identifier: str = "") -> SkillResult:
    from AgentCore.hospital import fhir_reader
    from AgentCore.hospital.discharge_validator import validate, spoken_summary

    def fail(text: str, code: str, target: str = "fhir") -> SkillResult:
        warning = audit_skill("discharge_check", "read", target, "check discharge summary (read only)",
                              ok=False, error=code)
        return SkillResult(text, ok=False, audit_warning=warning)

    try:
        client = (client_factory or fhir_reader.ReadOnlyFHIRClient)()
    except fhir_reader.NotConfigured:
        return SkillResult("No hospital system is connected on this PC, so I can't read discharge summaries.", ok=False)
    except fhir_reader.RefusedRequest as e:
        return fail(f"I won't read from that hospital system: {e}.", "refused")
    try:
        if identifier:
            matches = client.find_by_identifier(identifier)
        else:
            matches = client.find_patients(name)
        if not matches:
            return fail("No patient has exactly that full name. Say the full name, or the patient ID."
                        if not identifier else "No patient has that ID.", "no_match")
        if len(matches) > 1:
            return fail(f"{len(matches)} patients match, so I can't tell which one. Say the patient ID.", "ambiguous")
        patient = matches[0]
        target = f"fhir:Patient/{patient.get('id', '')}"
        episode = client.latest_episode(patient["id"])
        if episode is None:
            return fail("That patient has no stay recorded.", "no_stay", target)
        findings = validate(episode)
    except fhir_reader.ReadFailed as e:
        return fail(f"I couldn't read the record: {e}.", "read_failed")
    # Who-read-which-record trail: the record's ID, never the name spoken.
    warning = audit_skill("discharge_check", "read", target, "check discharge summary (read only)", ok=True)
    tail = _id_tail(patient)
    lead = f"Checked the record with ID ending {tail}. " if tail else ""
    return SkillResult(lead + spoken_summary(findings), audit_warning=warning)


def make_skills(client_factory: Optional[Callable] = None) -> List[Skill]:
    def handle(m, text):
        groups = m.groupdict()
        if groups.get("ident"):
            return check_discharge(identifier=groups["ident"].strip(" ?.,"), client_factory=client_factory)
        return check_discharge(groups["name"].strip(" ?.,"), client_factory)

    return [Skill("discharge_check", [
        r"^(?:check|validate|review) (?:the )?discharge (?:summary|summery|papers?) (?:for|of) patient (?:id|number) (?P<ident>\S+)$",
        r"^(?:check|validate|review) (?:the )?discharge (?:summary|summery|papers?) (?:for|of) (?P<name>.+)$",
        r"^is (?P<name>.+?)'s discharge summary (?:complete|ready|ok|okay)\??$",
    ], handle)]
