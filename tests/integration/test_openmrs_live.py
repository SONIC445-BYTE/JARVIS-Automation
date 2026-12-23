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
        self.addCleanup(self._close, stay)  # the next test counts the open stays
        self._entry(stay, "Admission", minutes_ago - 5)
        return stay

    def setUp(self):
        import tempfile
        os.environ["JARVIS_FHIR_TEST_SYSTEM"] = "1"
        for name in ("JARVIS_DISCHARGE_DIR", "JARVIS_EVENT_HEADS_DIR", "JARVIS_CLINICAL_AUDIT_LOG_DIR"):
            os.environ[name] = tempfile.mkdtemp()
        for name in ("JARVIS_EVENTS_KEY", "JARVIS_CLINICAL_AUDIT_KEY"):  # for this test only; a runner has no keyring
            os.environ[name] = base64.b64encode(secrets.token_bytes(32)).decode()
        self.visit_type = self._one("visittype?v=default&limit=100", "Facility Visit")
        self.kinds = {k: self._one("encountertype?v=default&limit=100", k) for k in ("Admission", "Discharge")}
        self.place = self._one("location?v=default&limit=100", "Inpatient Ward", "Outpatient Clinic")
        self.patients = [p["id"] for p in self._reader()._search("Patient", {}, 50)]
        self.clients = []

    def _reader(self):
        from AgentCore.hospital import fhir_reader
        return fhir_reader.ReadOnlyFHIRClient()

    def _board(self):
        from AgentCore.skills import NormalizingRegistry, discharge_board
        board = NormalizingRegistry(discharge_board.make_skills(client_factory=lambda: self.clients.append(self._reader()) or self.clients[-1]))

        def say(text):
            r = board.run(text)
            print(f"  > {text}\n    {r.text}")
            return r.text
        return say

    def _close(self, stay):
        self._rest("POST", f"visit/{stay['uuid']}", stopDatetime=self._stamp(0))

    def test_the_board_follows_what_the_ward_writes_down(self):
        first, second = self._admit(self.patients[-1], 300), self._admit(self.patients[-2], 200)
        say = self._board()
        self.assertIn("open with 2 stays from the test hospital", say("start the discharge board from the test hospital"))
        self.assertIn("The doctor hasn't said", say("what is holding bed 1"))
        self._entry(first, "Discharge", 40)
        self.assertIn("bed 1 may go home", say("check the discharge board against the hospital's system"))
        self.assertIn("the summary (doctor, for 4", say("what is holding bed 1"))
        self.assertIn("The hospital's system has that too", say("the doctor says bed 1 can go home"))
        self.assertIn("Nothing new", say("check the discharge board"))
        self._rest("POST", f"visit/{first['uuid']}", stopDatetime=self._stamp(1))
        self.assertIn("bed 1 has left", say("check the discharge board"))
        # A "no" said here is stronger than an older entry that is read later.
        self._entry(second, "Discharge", 30)
        self.assertIn("isn't to go home", say("the doctor says bed 2 cannot go home"))
        self.assertIn("bed 2 isn't to go home, but there is a discharge entry", say("check the discharge board"))
        self.assertIn("the discharge was stopped here", say("what is holding bed 2"))
        asked = [r for c in self.clients for r in c.requests_made]
        self.assertTrue(asked and all(r.startswith("GET ") for r in asked))
        print("JARVIS's own requests:", len(asked), "all GET")
        self.assertNotIn(second["uuid"], say("who can leave now"))

    def _order(self, stay, entry):
        """A medicine ordered the way OpenMRS wants it."""
        have = self._rest("GET", "orderentryconfig")
        drug = self._rest("GET", "drug?v=full&limit=1")["results"][0]
        unit = have["drugDispensingUnits"][0]["uuid"]
        return drug["uuid"], self._rest("POST", "order", type="drugorder", patient=stay["patient"], encounter=entry, careSetting=self._one("caresetting", "Outpatient"),
                                        orderer=self._rest("GET", "provider?limit=1")["results"][0]["uuid"], drug=drug["uuid"], concept=drug["concept"]["uuid"], dose=1,
                                        doseUnits=have["drugDosingUnits"][0]["uuid"], route=have["drugRoutes"][0]["uuid"], frequency=have["orderFrequencies"][0]["uuid"],
                                        quantity=10, quantityUnits=unit, numRefills=0)["uuid"]

    def _give_out(self, stay, entry, drug, order):
        import requests
        body = {"resourceType": "MedicationDispense", "status": "completed", "subject": {"reference": f"Patient/{stay['patient']}"}, "context": {"reference": f"Encounter/{entry}"},
                "authorizingPrescription": [{"reference": f"MedicationRequest/{order}"}], "medicationReference": {"reference": f"Medication/{drug}"}, "quantity": {"value": 10},
                "whenHandedOver": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S+00:00")}
        r = requests.post(os.environ["JARVIS_FHIR_BASE_URL"] + "/MedicationDispense", json=body, timeout=60, headers={"Content-Type": "application/fhir+json"},
                          auth=(os.environ["JARVIS_FHIR_USER"], os.environ["JARVIS_FHIR_PASSWORD"]))
        self.assertLess(r.status_code, 300, f"MedicationDispense: {r.status_code} {r.text[:900]}")

    def test_the_medicines_for_home(self):
        stay = self._admit(self.patients[-3], 100)
        entry = self._entry(stay, "Discharge", 20)
        try:
            drug, order = self._order(stay, entry)
        except (AssertionError, KeyError, IndexError) as e:
            self.skipTest(f"the demo took no order from this test: {e}")
        say = self._board()
        self.assertIn("0 of 1 given out", say("start the discharge board from the test hospital"))
        self.assertIn("The hospital's system shows 0 of 1 given out", say("the medicines for bed 1 are given"))
        try:
            self._give_out(stay, entry, drug, order)
        except AssertionError as e:
            self.skipTest(f"the demo took no dispensing from this test: {e}")
        self.assertIn("the medicines for bed 1, done", say("check the discharge board"))


if __name__ == "__main__":
    unittest.main()
