"""Reading a hospital system for the discharge board. All data here is invented."""
import pytest

from AgentCore.hospital import fhir_reader as fr
from tests.test_fhir_read_harness import BASE, FakeResponse, _client


class Pages:
    """A server that answers page after page."""
    trust_env = True

    def __init__(self, *bundles):
        self.bundles, self.urls = list(bundles), []

    def request(self, method, url, params=None, **kw):
        assert method == "GET"
        self.urls.append(url)
        return FakeResponse(200, self.bundles.pop(0))


def _page(n, further=None):
    return {"resourceType": "Bundle", "entry": [{"resource": {"resourceType": "Encounter", "id": str(n)}}], "link": [{"relation": "self", "url": "x"}] + ([{"relation": "next", "url": further}] if further else [])}


def _reader(*bundles):
    return fr.ReadOnlyFHIRClient(base_url=BASE, session=Pages(*bundles))


def test_all_pages_are_read():
    c = _reader(_page(1, f"{BASE}?_getpages=abc&_getpagesoffset=50"), _page(2, f"{BASE}/Encounter?page=3"), _page(3))
    assert [e["id"] for e in c.pages("Encounter", {}, 100)] == ["1", "2", "3"]
    assert c._session.urls == [f"{BASE}/Encounter", f"{BASE}?_getpages=abc&_getpagesoffset=50", f"{BASE}/Encounter?page=3"]
    assert c.requests_made == ["GET Encounter"] * 3


def test_no_more_than_asked_for():
    c = _reader(_page(1, f"{BASE}?p=2"), _page(2, f"{BASE}?p=3"), _page(3))
    assert len(c.pages("Encounter", {}, 2)) == 2 and len(c._session.urls) == 2


@pytest.mark.parametrize("further", ["http://localhost:8080/openmrs/ws/rest/v1/user?x=1", f"{BASE}/../../rest/v1/user", "http://localhost:8080/openmrs/ws/fhir2/R4evil?x=1"])
def test_the_next_page_must_be_of_the_same_system(further):
    with pytest.raises(fr.ReadFailed):
        _reader(_page(1, further), _page(2)).pages("Encounter", {}, 100)


def test_the_next_page_is_asked_for_here_whatever_host_it_names():
    """A hospital server behind another address writes its own name into the links."""
    c = _reader(_page(1, "http://evil.example/openmrs/ws/fhir2/R4?p=2"), _page(2))
    c.pages("Encounter", {}, 100)
    assert c._session.urls[1] == f"{BASE}?p=2"


def test_the_survey_prints_no_patient_data(capsys, monkeypatch):
    from tools import hospital_survey
    c = _client()
    c._session.table["metadata"] = (200, {"resourceType": "CapabilityStatement", "rest": [{"resource": [{"type": t} for t in ("Encounter", "Condition", "MedicationRequest", "Patient")]}]})
    monkeypatch.setattr(fr, "ReadOnlyFHIRClient", lambda: c)
    assert hospital_survey.main() == 0
    said = capsys.readouterr().out
    assert "Encounter" in said and "MedicationDispense" in said
    for secret in ("Asha", "Synthetic", "SYN-0001", "Dengue", "A90", "2026-1", "WBMC"):
        assert secret not in said
