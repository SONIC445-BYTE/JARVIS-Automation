"""
Live check of the read-only harness against a real OpenMRS (reference
application, synthetic demo data only) started in Docker by
.github/workflows/openmrs-harness.yml. Skipped unless JARVIS_FHIR_LIVE=1.
"""
import os
import unittest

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


if __name__ == "__main__":
    unittest.main()
