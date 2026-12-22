"""
Read-only hospital-system harness (Stage 1 item 2) and the flag-only
discharge-summary validator. All data here is synthetic.

What must always hold: the client can only GET; only allowed hosts (this
PC by default); no environment proxy; nothing is written; spoken output
never carries patient details.
"""
import ast
import os
import unittest
from pathlib import Path
from unittest import mock

from AgentCore.hospital import fhir_reader as fr
from AgentCore.hospital.discharge_validator import (
    validate, spoken_summary, MISSING, INCONSISTENT, CHECK, CANT_CHECK, OK, FIELD_LIST_STATUS)

ROOT = Path(__file__).resolve().parent.parent
BASE = "http://localhost:8080/openmrs/ws/fhir2/R4"


def _bundle(*resources):
    return {"resourceType": "Bundle", "entry": [{"resource": r} for r in resources]}


PATIENT = {"resourceType": "Patient", "id": "p1", "name": [{"family": "Synthetic", "given": ["Asha"]}],
           "identifier": [{"value": "SYN-0001"}]}
STAY = {"resourceType": "Encounter", "id": "v1", "period": {"start": "2026-12-01T09:00:00", "end": "2026-12-05T11:00:00"},
        "hospitalization": {"dischargeDisposition": {"text": "Stable"}},
        "participant": [{"individual": {"reference": "Practitioner/d1"}}]}
OLDER = {"resourceType": "Encounter", "id": "v0", "period": {"start": "2026-10-01T09:00:00", "end": "2026-10-02T09:00:00"}}
CONDITION = {"resourceType": "Condition", "encounter": {"reference": "Encounter/v1"}, "code": {"coding": [{"system": "http://hl7.org/fhir/sid/icd-10", "code": "A90"}],
                                                   "text": "Dengue fever"}}
DOCTOR = {"resourceType": "Practitioner", "id": "d1", "identifier": [{"value": "WBMC-12345"}]}
MED = {"resourceType": "MedicationRequest", "id": "m1", "encounter": {"reference": "Encounter/v1"}}
PROC = {"resourceType": "Procedure", "id": "pr1", "encounter": {"reference": "Encounter/v1"}}


class FakeResponse:
    def __init__(self, status, body):
        self.status_code, self._body = status, body

    def json(self):
        return self._body


class FakeSession:
    """Answers GETs from a table; records every call."""
    trust_env = True

    def __init__(self, table):
        self.table, self.calls = table, []

    def request(self, method, url, params=None, **kw):
        self.calls.append((method, url, params, kw))
        path = url[len(BASE) + 1:] if url.startswith(BASE) else url
        key = path.split("?")[0]
        status, body = self.table.get(key, (404, {}))
        return FakeResponse(status, body)


def _table(**over):
    t = {
        "metadata": (200, {"resourceType": "CapabilityStatement"}),
        "Patient": (200, _bundle(PATIENT)),
        "Patient/p1": (200, PATIENT),
        "Encounter": (200, _bundle(OLDER, STAY)),
        "Condition": (200, _bundle(CONDITION)),
        "Procedure": (200, _bundle(PROC)),
        "MedicationRequest": (200, _bundle(MED)),
        "Practitioner/d1": (200, DOCTOR),
    }
    t.update(over)
    return t


def _client(table=None, **kw):
    return fr.ReadOnlyFHIRClient(base_url=BASE, user="u", password="p", session=FakeSession(table or _table()), **kw)


class TestReadOnlyByStructure(unittest.TestCase):
    def test_only_get_is_possible(self):
        c = _client()
        for verb in ("POST", "PUT", "PATCH", "DELETE"):
            with self.assertRaises(fr.RefusedRequest):
                c._request(verb, "Patient")
        self.assertEqual(c._session.calls, [])
        for name in ("create", "update", "delete", "post", "put", "patch", "write"):
            self.assertFalse(hasattr(c, name), name)

    def test_source_has_one_request_call_and_it_is_get(self):
        tree = ast.parse((ROOT / "AgentCore" / "hospital" / "fhir_reader.py").read_text(encoding="utf-8"))
        calls = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                 and n.func.attr in ("request", "get", "post", "put", "patch", "delete")
                 and isinstance(n.func.value, ast.Attribute) and n.func.value.attr == "_session"]
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0].args[0].value, "GET")

    def test_off_pc_systems_must_use_https(self):
        with self.assertRaises(fr.RefusedRequest):
            fr.ReadOnlyFHIRClient(base_url="http://hmis.local/R4", allowed_hosts=["hmis.local"], session=FakeSession({}))
        fr.ReadOnlyFHIRClient(base_url="https://hmis.local/R4", allowed_hosts=["hmis.local"], session=FakeSession({}))

    def test_only_allowed_hosts(self):
        with self.assertRaises(fr.RefusedRequest):
            fr.ReadOnlyFHIRClient(base_url="https://fhir.example.com/R4", session=FakeSession({}))
        with self.assertRaises(fr.RefusedRequest):
            fr.ReadOnlyFHIRClient(base_url="ftp://localhost/R4", session=FakeSession({}))
        c = fr.ReadOnlyFHIRClient(base_url="https://hmis.local/R4", allowed_hosts=["hmis.local"], session=FakeSession({}))
        self.assertEqual(c.allowed_hosts, {"hmis.local"})
        with mock.patch.dict(os.environ, {"JARVIS_FHIR_ALLOWED_HOSTS": "10.0.0.5"}):
            fr.ReadOnlyFHIRClient(base_url="https://10.0.0.5/R4", session=FakeSession({}))

    def test_absolute_links_to_other_hosts_are_refused(self):
        c = _client()
        with self.assertRaises(fr.RefusedRequest):
            c._request("GET", "https://evil.example.com/Patient")

    def test_no_environment_proxy_and_no_redirects(self):
        import requests
        with mock.patch.object(requests, "Session") as S:
            S.return_value = mock.Mock()
            c = fr.ReadOnlyFHIRClient(base_url=BASE)
        self.assertFalse(c._session.trust_env)
        c = _client()
        c.capability()
        self.assertIs(c._session.calls[0][3]["allow_redirects"], False)

    def test_not_configured(self):
        with mock.patch.dict(os.environ, {"JARVIS_FHIR_BASE_URL": ""}):
            with self.assertRaises(fr.NotConfigured):
                fr.ReadOnlyFHIRClient()

    def test_read_failures_are_named_without_detail(self):
        c = _client(_table(Patient=(401, {})))
        with self.assertRaises(fr.ReadFailed) as cm:
            c.find_patients("asha")
        self.assertIn("sign-in", str(cm.exception))


class TestEpisode(unittest.TestCase):
    def test_latest_stay_and_its_record(self):
        c = _client()
        ep = c.latest_episode("p1")
        self.assertEqual(ep.encounter["id"], "v1")
        self.assertEqual(len(ep.conditions), 1)
        self.assertEqual(ep.practitioners[0]["id"], "d1")
        self.assertTrue(all(r.startswith("GET ") for r in c.requests_made))
        self.assertEqual({m for (m, *_rest) in c._session.calls}, {"GET"})

    def test_only_this_stays_items_count(self):
        # Review F-1: an old admission's diagnosis, medicine or doctor must
        # never make this stay look complete.
        old = lambda r: dict(r, encounter={"reference": "Encounter/v0"})
        older = dict(OLDER, participant=[{"individual": {"reference": "Practitioner/d1"}}])
        stay = dict(STAY, participant=[])
        t = _table(Encounter=(200, _bundle(older, stay)), Condition=(200, _bundle(old(CONDITION))),
                   MedicationRequest=(200, _bundle(old(MED))), Procedure=(200, _bundle(old(PROC))))
        ep = _client(t).latest_episode("p1")
        self.assertEqual((ep.conditions, ep.medications, ep.procedures, ep.practitioners), ([], [], [], []))
        self.assertEqual(ep.unlinked, {"conditions": 1, "procedures": 1, "medications": 1})
        s = {f.field: f.status for f in validate(ep)}
        self.assertEqual(s["final diagnosis"], CHECK)
        self.assertEqual(s["treating doctor"], MISSING)
        self.assertEqual(s["discharge medicines"], CHECK)

    def test_sub_encounters_of_the_stay_count(self):
        sub = {"resourceType": "Encounter", "id": "e5", "partOf": {"reference": "Encounter/v1"},
               "participant": [{"individual": {"reference": "Practitioner/d1"}}]}
        stay = dict(STAY, participant=[])
        t = _table(Encounter=(200, _bundle(OLDER, stay, sub)),
                   Condition=(200, _bundle(dict(CONDITION, encounter={"reference": "Encounter/e5"}))))
        ep = _client(t).latest_episode("p1")
        self.assertEqual(len(ep.conditions), 1)
        self.assertEqual(ep.practitioners[0]["id"], "d1")

    def test_missing_optional_resources_count_as_none_recorded(self):
        c = _client(_table(Procedure=(404, {}), MedicationRequest=(404, {})))
        ep = c.latest_episode("p1")
        self.assertEqual((ep.procedures, ep.medications), ([], []))


class TestValidator(unittest.TestCase):
    def _ep(self, **over):
        ep = _client().latest_episode("p1")
        for k, v in over.items():
            setattr(ep, k, v)
        return ep

    def _status(self, findings):
        return {f.field: f.status for f in findings}

    def test_complete_record(self):
        s = self._status(validate(self._ep()))
        self.assertTrue(all(v in (OK, CANT_CHECK) for v in s.values()), s)
        self.assertEqual(s["follow-up advice"], CANT_CHECK)
        self.assertEqual(s["signature"], CANT_CHECK)

    def test_gaps_are_flagged(self):
        stay = dict(STAY, period={"start": "2026-12-05T09:00:00", "end": "2026-12-01T09:00:00"})
        stay.pop("hospitalization")
        ep = self._ep(encounter=stay, conditions=[{"code": {"text": "fever"}}], practitioners=[], medications=[])
        s = self._status(validate(ep))
        self.assertEqual(s["discharge date"], INCONSISTENT)
        self.assertEqual(s["final diagnosis"], CHECK)   # no ICD-10 code
        self.assertEqual(s["treating doctor"], MISSING)
        self.assertEqual(s["discharged to"], MISSING)
        self.assertEqual(s["discharge medicines"], CHECK)

    def test_dates_compare_as_dates_across_time_zones(self):
        # 10:00 +05:30 is 04:30 UTC, i.e. AFTER 04:00 UTC: not inconsistent.
        stay = dict(STAY, period={"start": "2026-12-01T04:00:00Z", "end": "2026-12-01T10:00:00+05:30"})
        self.assertEqual(self._status(validate(self._ep(encounter=stay)))["discharge date"], OK)
        stay = dict(STAY, period={"start": "2026-12-01T04:00:00Z", "end": "2026-12-01T09:00:00+05:30"})
        self.assertEqual(self._status(validate(self._ep(encounter=stay)))["discharge date"], INCONSISTENT)

    def test_where_discharged_is_not_called_clinical_condition(self):
        s = self._status(validate(self._ep()))
        self.assertEqual(s["discharged to"], OK)
        self.assertEqual(s["condition at discharge"], CANT_CHECK)

    def test_open_stay_has_no_discharge_date(self):
        stay = dict(STAY, period={"start": "2026-12-01T09:00:00"})
        self.assertEqual(self._status(validate(self._ep(encounter=stay)))["discharge date"], MISSING)

    def test_spoken_summary_carries_no_patient_details(self):
        ep = self._ep(practitioners=[], conditions=[])
        text = spoken_summary(validate(ep))
        for detail in ("Asha", "Synthetic", "SYN-0001", "Dengue", "A90", "2026", "WBMC"):
            self.assertNotIn(detail, text)
        self.assertIn("treating doctor", text)
        self.assertIn("haven't changed anything", text)
        self.assertIn("DRAFT", FIELD_LIST_STATUS)

    def test_every_flag_names_its_rule(self):
        for f in validate(self._ep()):
            self.assertTrue(f.rule.startswith("D"), f.field)

    def test_validator_never_writes(self):
        c = _client()
        validate(c.latest_episode("p1"))
        self.assertEqual({m for (m, *_rest) in c._session.calls}, {"GET"})


class TestVoiceSkill(unittest.TestCase):
    def _run(self, text, table=None):
        from AgentCore.skills import discharge
        from AgentCore.skills.base import SkillRegistry
        reg = SkillRegistry(discharge.make_skills(client_factory=lambda: _client(table)))
        with mock.patch("AgentCore.skills.discharge.audit_skill", return_value="") as audit:
            return reg.run(text), audit

    def test_check_by_full_name_reads_back_the_id_tail(self):
        result, audit = self._run("check the discharge summary for asha synthetic")
        self.assertTrue(result.ok)
        self.assertIn("ID ending 0001", result.text)
        self.assertIn("I can't check", result.text)
        self.assertNotIn("Asha", result.text)
        self.assertEqual(audit.call_args.args[2], "fhir:Patient/p1")

    def test_partial_name_is_not_accepted(self):
        # Review F-2: FHIR name search is partial; "asha" alone must not pick
        # Asha Synthetic.
        result, audit = self._run("check the discharge summary for asha")
        self.assertFalse(result.ok)
        self.assertIn("exactly that full name", result.text)
        self.assertEqual(audit.call_args.kwargs["error"], "no_match")  # failed attempts are audited too

    def test_two_patients_with_the_same_full_name_stop(self):
        two = _bundle(PATIENT, dict(PATIENT, id="p2"))
        result, _ = self._run("check the discharge summary for asha synthetic", _table(Patient=(200, two)))
        self.assertFalse(result.ok)
        self.assertIn("2 patients match", result.text)

    def test_by_patient_id(self):
        result, audit = self._run("check the discharge summary for patient id SYN-0001")
        self.assertTrue(result.ok)
        self.assertEqual(audit.call_args.args[2], "fhir:Patient/p1")

    def test_failed_read_is_audited(self):
        result, audit = self._run("check the discharge summary for asha synthetic", _table(Patient=(500, {})))
        self.assertFalse(result.ok)
        self.assertFalse(audit.call_args.kwargs["ok"])

    def test_not_connected(self):
        from AgentCore.skills.discharge import check_discharge
        with mock.patch.dict(os.environ, {"JARVIS_FHIR_BASE_URL": ""}):
            r = check_discharge("asha")
        self.assertFalse(r.ok)
        self.assertIn("No hospital system is connected", r.text)

    def test_registered_in_the_default_skills(self):
        from AgentCore.skills import build_default_registry
        names = [s.name for s in build_default_registry().skills]
        self.assertIn("discharge_check", names)


if __name__ == "__main__":
    unittest.main()
