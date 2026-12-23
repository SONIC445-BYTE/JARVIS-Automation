"""
Live check of the read-only harness against a real OpenMRS (reference
application, synthetic demo data only) started in Docker by
.github/workflows/openmrs-harness.yml. Skipped unless JARVIS_FHIR_LIVE=1.
"""
import base64
import os
import secrets
import unittest
from datetime import datetime, timedelta, timezone

LIVE = os.environ.get("JARVIS_FHIR_LIVE") == "1"


@unittest.skipUnless(LIVE, "needs the OpenMRS container (openmrs-harness workflow)")
class TestOpenMRSLive(unittest.TestCase):
    def setUp(self):
        from AgentCore.hospital.fhir_reader import ReadOnlyFHIRClient
        self.client = ReadOnlyFHIRClient()  # JARVIS_FHIR_* from the workflow

    def test_capability_statement(self):
        cap = self.client.capability()
        self.assertEqual(cap.get("resourceType"), "CapabilityStatement")
        print("FHIR version:", cap.get("fhirVersion"), "| software:", (cap.get("software") or {}).get("name"))

    def test_reads_a_stay_and_validates_it_without_writing(self):
        from AgentCore.hospital.discharge_validator import validate, spoken_summary
        patients = self.client._search("Patient", {}, 20)
        self.assertTrue(patients, "the demo database has no patients")
        checked = 0
        for p in patients:
            ep = self.client.latest_episode(p["id"])
            if ep is None:
                continue
            findings = validate(ep)
            text = spoken_summary(findings)
            names = [n.get("family", "") for n in p.get("name", []) if n.get("family")]
            for name in names:
                self.assertNotIn(name, text)
            print("stay", ep.encounter.get("id", "")[:8], "->", {f.field: f.status for f in findings})
            checked += 1
            if checked >= 3:
                break
        self.assertGreater(checked, 0, "no demo patient had a recorded stay")
        self.assertTrue(all(r.startswith("GET ") for r in self.client.requests_made))
        print("requests:", len(self.client.requests_made), "all GET")

    def test_writes_are_impossible_even_against_a_live_server(self):
        from AgentCore.hospital.fhir_reader import RefusedRequest
        before = len(self.client.requests_made)
        with self.assertRaises(RefusedRequest):
            self.client._request("POST", "Patient")
        self.assertEqual(len(self.client.requests_made), before)


@unittest.skipUnless(LIVE, "needs the OpenMRS container (openmrs-harness workflow)")
class TestDischargeBoardLive(unittest.TestCase):
    """The discharge board (part 2.2) against a real OpenMRS. Its demo data has no open
    stay, so this test makes some, the way a ward would: through OpenMRS's own interface,
    with requests of its own. JARVIS itself only reads, which is checked at the end."""

    def _rest(self, method, path, **body):
        import requests
        base = os.environ["JARVIS_FHIR_BASE_URL"].split("/ws/")[0] + "/ws/rest/v1/"
        r = requests.request(method, base + path, json=body or None, timeout=60, auth=(os.environ["JARVIS_FHIR_USER"], os.environ["JARVIS_FHIR_PASSWORD"]))
        self.assertLess(r.status_code, 300, f"{method} {path}: {r.status_code} {r.text[:600]}")
        return r.json()

    def _one(self, path, *names):
        rows = self._rest("GET", path)["results"]
        for name in names:
            for row in rows:
                if row["display"].lower() == name.lower():
                    return row["uuid"]
        self.fail(f"{path}: none of {names} in {[r['display'] for r in rows]}")

    def _stamp(self, minutes_ago):
        return (datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%S.000+0000")

    def _entry(self, stay, name, minutes_ago):
        return self._rest("POST", "encounter", patient=stay["patient"], visit=stay["uuid"], encounterDatetime=self._stamp(minutes_ago), encounterType=self.kinds[name], location=self.place)["uuid"]

    def _admit(self, patient, minutes_ago):
        stay = {"patient": patient, "uuid": self._rest("POST", "visit", patient=patient, visitType=self.visit_type, startDatetime=self._stamp(minutes_ago), location=self.place)["uuid"]}
        self._entry(stay, "Admission", minutes_ago - 5)
        return stay

    def test_the_board_follows_what_the_ward_writes_down(self):
        import tempfile
        from AgentCore.hospital import fhir_reader
        from AgentCore.skills import NormalizingRegistry, discharge_board
        self.visit_type = self._one("visittype?v=default&limit=100", "Facility Visit")
        self.kinds = {k: self._one("encountertype?v=default&limit=100", k) for k in ("Admission", "Discharge")}
        self.place = self._one("location?v=default&limit=100", "Inpatient Ward", "Outpatient Clinic")
        reader = fhir_reader.ReadOnlyFHIRClient()
        patients = [p["id"] for p in reader._search("Patient", {}, 50)]
        first, second = self._admit(patients[-1], 300), self._admit(patients[-2], 200)

        clients = []
        os.environ["JARVIS_FHIR_TEST_SYSTEM"] = "1"
        for name in ("JARVIS_DISCHARGE_DIR", "JARVIS_EVENT_HEADS_DIR", "JARVIS_CLINICAL_AUDIT_LOG_DIR"):
            os.environ[name] = tempfile.mkdtemp()
        for name in ("JARVIS_EVENTS_KEY", "JARVIS_CLINICAL_AUDIT_KEY"):  # for this test only; a runner has no keyring
            os.environ[name] = base64.b64encode(secrets.token_bytes(32)).decode()
        board = NormalizingRegistry(discharge_board.make_skills(client_factory=lambda: clients.append(fhir_reader.ReadOnlyFHIRClient()) or clients[-1]))

        def say(text):
            r = board.run(text)
            print(f"  > {text}\n    {r.text}")
            return r.text
        self.assertIn("open with 2 stays from the test hospital", say("start the discharge board from the test hospital"))
        self.assertIn("The doctor hasn't said", say("what is holding bed 1"))
        self._entry(first, "Discharge", 40)
        self.assertIn("bed 1 may go home", say("check the discharge board against the hospital's system"))
        self.assertIn("the summary (doctor, for 4", say("what is holding bed 1"))
        self.assertIn("The hospital's system has that too", say("the doctor says bed 1 can go home"))
        self.assertIn("Nothing new", say("check the discharge board"))
        self._rest("POST", f"visit/{first['uuid']}", stopDatetime=self._stamp(1))
        self.assertIn("bed 1 has left", say("check the discharge board"))
        self.assertIn("The doctor hasn't said", say("what is holding bed 2"))
        asked = [r for c in clients for r in c.requests_made]
        self.assertTrue(asked and all(r.startswith("GET ") for r in asked))
        print("JARVIS's own requests:", len(asked), "all GET")
        self.assertNotIn(second["uuid"], say("who can leave now"))


if __name__ == "__main__":
    unittest.main()
