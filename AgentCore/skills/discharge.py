"""
"Check the discharge summary for <patient>": reads the patient's latest stay
from the connected hospital system (read only) and says which fields a
discharge summary would be missing. Flag only; it changes nothing.

Out loud it never repeats the patient's name or any clinical detail. If the
name matches more than one patient it says so and stops, rather than
picking one.
"""
from __future__ import annotations

from typing import Callable, List, Optional

from .base import Skill, SkillResult, audit_skill


def check_discharge(name: str, client_factory: Optional[Callable] = None) -> SkillResult:
    from AgentCore.hospital import fhir_reader
    from AgentCore.hospital.discharge_validator import validate, spoken_summary
    try:
        client = (client_factory or fhir_reader.ReadOnlyFHIRClient)()
    except fhir_reader.NotConfigured:
        return SkillResult("No hospital system is connected on this PC, so I can't read discharge summaries.", ok=False)
    except fhir_reader.RefusedRequest as e:
        return SkillResult(f"I won't read from that hospital system: {e}.", ok=False)
    try:
        matches = client.find_patients(name)
        if not matches:
            return SkillResult("I couldn't find a patient with that name.", ok=False)
        if len(matches) > 1:
            return SkillResult(f"{len(matches)} patients match that name, so I can't tell which one. "
                               "Say the full name or the patient ID.", ok=False)
        episode = client.latest_episode(matches[0]["id"])
        if episode is None:
            return SkillResult("That patient has no stay recorded.", ok=False)
        findings = validate(episode)
    except fhir_reader.ReadFailed as e:
        return SkillResult(f"I couldn't read the record: {e}.", ok=False)
    # Who-read-which-record trail: the record's ID, never the name spoken.
    warning = audit_skill("discharge_check", "read", f"fhir:Patient/{matches[0]['id']}",
                          "check discharge summary (read only)", ok=True)
    return SkillResult(spoken_summary(findings), audit_warning=warning)


def make_skills(client_factory: Optional[Callable] = None) -> List[Skill]:
    def handle(m, text):
        return check_discharge(m.group("name").strip(" ?.,"), client_factory)

    return [Skill("discharge_check", [
        r"^(?:check|validate|review) (?:the )?discharge (?:summary|summery|papers?) (?:for|of) (?P<name>.+)$",
        r"^is (?P<name>.+?)'s discharge summary (?:complete|ready|ok|okay)\??$",
    ], handle)]
