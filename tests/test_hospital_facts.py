"""Reading a hospital system for the discharge board. All data here is invented."""
from datetime import datetime, timedelta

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
    monkeypatch.delenv("JARVIS_FHIR_TEST_SYSTEM", raising=False)
    assert hospital_survey.main() == 1 and c.requests_made == []  # not without the mark of a test system
    capsys.readouterr()
    monkeypatch.setenv("JARVIS_FHIR_TEST_SYSTEM", "1")
    assert hospital_survey.main() == 0
    said = capsys.readouterr().out
    assert "Encounter" in said and "MedicationDispense" in said
    for secret in ("Asha", "Synthetic", "SYN-0001", "Dengue", "A90", "2026-1", "WBMC"):
        assert secret not in said


# -- the discharge board and a hospital's test system -----------------------

class Hospital:
    """A small hospital system: visits, their entries, orders, dispensings. Answers GET only."""
    trust_env = True

    def __init__(self):
        self.visits, self.entries, self.orders, self.dispensed, self.asked = {}, [], [], [], []
        self.down = self.no_dispensing = False
        self.broken = set()

    def visit(self, who, start, *entries, end=None):
        self.visits[f"v-{who}"] = {"resourceType": "Encounter", "id": f"v-{who}", "status": "unknown", "subject": {"reference": f"Patient/{who}"}, "period": {"start": start, **({"end": end} if end else {})}, "type": [{"coding": [{"display": "Facility Visit"}]}]}
        for name, at in entries:
            self.entry(who, name, at)

    def entry(self, who, name, at):
        self.entries.append({"resourceType": "Encounter", "id": f"e-{who}-{len(self.entries)}", "status": "unknown", "subject": {"reference": f"Patient/{who}"}, "period": {"start": at},
                             "partOf": {"reference": f"Encounter/v-{who}", "type": "Encounter"}, "type": [{"coding": [{"system": "x", "code": "1"}, {"display": name}]}]})
        return self.entries[-1]["id"]

    def order(self, who, entry, status="active"):
        self.orders.append({"resourceType": "MedicationRequest", "id": f"m{len(self.orders)}", "status": status, "subject": {"reference": f"Patient/{who}"}, "encounter": {"reference": f"Encounter/{entry}"}})
        return self.orders[-1]["id"]

    def give(self, who, order, at="2026-12-23T11:40:00", status="completed"):
        self.dispensed.append({"resourceType": "MedicationDispense", "id": f"d{len(self.dispensed)}", "status": status, "subject": {"reference": f"Patient/{who}"}, "authorizingPrescription": [{"reference": f"MedicationRequest/{order}"}], **({"whenHandedOver": at} if at else {})})

    def request(self, method, url, params=None, **kw):
        assert method == "GET", "JARVIS tried to write into the hospital's system"
        self.asked.append((url, dict(params or {})))
        if self.down:
            raise ConnectionError("down")
        path = url[len(BASE) + 1:]
        kind_of, _, one = path.partition("/")
        if one:
            found = self.visits.get(one)
            return FakeResponse(200, found) if found and one not in self.broken else FakeResponse(404 if not found else 500, {})
        if kind_of == "MedicationDispense" and self.no_dispensing:
            return FakeResponse(404, {})
        rows = {"Encounter": [*self.visits.values(), *self.entries], "MedicationRequest": self.orders, "MedicationDispense": self.dispensed}[kind_of]
        rows = [r for r in rows if not (params or {}).get("patient") or r["subject"]["reference"] == f"Patient/{params['patient']}"]
        return FakeResponse(200, {"resourceType": "Bundle", "entry": [{"resource": r} for r in rows]})


class Board:
    def __init__(self, hospital):
        from AgentCore.skills import NormalizingRegistry, discharge_board
        self.now, self.hospital = datetime(2026, 12, 23, 12, 0), hospital
        self.reg = NormalizingRegistry(discharge_board.make_skills(clock=lambda: self.now, client_factory=lambda: fr.ReadOnlyFHIRClient(base_url=BASE, session=hospital)))

    def __call__(self, text, after=0):
        self.now += timedelta(minutes=after)
        self.last = self.reg.run(text)
        return self.last.text

    def bed(self, n):
        from AgentCore.hospital.discharge_board import DischargeBoard
        return next(b for b in DischargeBoard(clock=lambda: self.now).view() if b["bed"] == n)

    def state(self, n, step):
        return next(s["state"] for s in self.bed(n)["steps"] if s["id"] == step)


@pytest.fixture
def hospital(monkeypatch):
    monkeypatch.setenv("JARVIS_FHIR_TEST_SYSTEM", "1")
    h = Hospital()
    h.visit("asha", "2026-12-18T09:00:00", ("Admission", "2026-12-18T10:00:00"), ("Visit Note", "2026-12-20T10:00:00"))
    h.visit("ravi", "2026-12-20T09:00:00", ("Admission", "2026-12-20T10:00:00"), ("Discharge", "2026-12-23T11:20:00"))
    h.visit("opd", "2026-12-23T09:00:00", ("Consultation", "2026-12-23T09:10:00"))  # not an in-patient
    h.visit("gone", "2026-12-10T09:00:00", ("Admission", "2026-12-10T10:00:00"), end="2026-12-12T10:00:00")
    return h


@pytest.fixture
def board(hospital):
    b = Board(hospital)
    b("start the discharge board from the test hospital")
    return b


def test_the_open_in_patient_stays_become_beds(board):
    assert board.last.ok and board.last.text == ("The practice discharge board is open with 2 stays from the test hospital. Its system doesn't say who lies in which bed, so I numbered them. I looked at stays of the last 60 days. "
                                                 "From the hospital's system: bed 2 may go home, since 11:20 AM.")
    assert board.bed(1)["state"] == "in" and board.bed(2)["state"] == "held" and board.state(2, "may_go") == "seen" and board.state(2, "summary") == "open"
    assert board("what is holding bed 2") == "Bed 2 is waiting for the summary (doctor, for 40 minutes) and the medicines (pharmacy, for 40 minutes). 5 more steps come after that."


def test_nothing_about_the_patients_is_kept(board, capsys):
    from AgentCore.hospital.discharge_board import DischargeBoard, folder
    board("check the discharge board against the hospital system")
    kept = "".join(p.read_text(encoding="utf-8", errors="replace") for p in folder().rglob("*") if p.is_file())
    for secret in ("asha", "ravi", "Visit Note", "Patient/"):
        assert secret not in kept.replace("v-asha", "").replace("v-ravi", "")
    assert DischargeBoard().stays() == {1: "v-asha", 2: "v-ravi"} and "v-ravi" not in (folder() / "list.js").read_text(encoding="utf-8")


def test_only_a_system_marked_as_a_test_system(hospital, monkeypatch):
    monkeypatch.delenv("JARVIS_FHIR_TEST_SYSTEM")
    b = Board(hospital)
    assert "written permission" in b("start the discharge board from the hospital system") and not b.last.ok and hospital.asked == []


def test_no_hospital_system_at_all(monkeypatch):
    monkeypatch.setenv("JARVIS_FHIR_TEST_SYSTEM", "1")
    monkeypatch.delenv("JARVIS_FHIR_BASE_URL", raising=False)
    b = Board(Hospital())
    from AgentCore.skills import NormalizingRegistry, discharge_board
    b.reg = NormalizingRegistry(discharge_board.make_skills())
    assert "No hospital system is connected" in b("start the discharge board from the hospital")


def test_the_pharmacys_word_and_its_own_entry_are_one_source(board, hospital):
    order = hospital.order("ravi", hospital.entries[3]["id"])
    assert board.state(2, "medicines") == "open"
    board("the medicines for bed 2 are given")
    assert board.state(2, "medicines") == "said"
    assert board("check the discharge board") == "Not the same: the medicines for bed 2: called done here, but there 0 of 1 given out."
    assert board.state(2, "medicines") == "said"  # a system written up late doesn't undo what was said
    assert "Called done, but not in the hospital's system: the medicines (0 of 1 given out)." in board("what is holding bed 2")
    hospital.give("ravi", order)
    assert board("check the discharge board", after=5) == "From the hospital's system: the medicines for bed 2, done, since 11:40 AM."
    assert board.state(2, "medicines") == "said"
    assert board("check the discharge board") == "Nothing new in the hospital's system." and board.last.ok
    board("the family confirms the medicines for bed 2")
    assert board.state(2, "medicines") == "confirmed"


def test_the_family_and_the_system_are_two_sources(board, hospital):
    hospital.give("ravi", hospital.order("ravi", hospital.entries[3]["id"]))
    board("check the discharge board")
    board("the family confirms the medicines for bed 2")
    assert board.state(2, "medicines") == "confirmed"


def test_a_person_can_agree_with_the_system(board):
    assert board("the doctor says bed 2 can go home") == "Written down. The hospital's system has that too, since 11:20 AM."
    assert board.state(2, "may_go") == "said"  # the doctor's word and the doctor's entry


def test_part_of_the_medicines(board, hospital):
    entry = hospital.entries[3]["id"]
    first, second = hospital.order("ravi", entry), hospital.order("ravi", entry)
    hospital.order("ravi", entry, status="cancelled")
    hospital.order("ravi", hospital.entries[2]["id"])  # ordered on the ward, not for home
    hospital.give("ravi", first)
    hospital.give("ravi", second, status="declined")
    assert board("check the discharge board") == "From the hospital's system: the medicines for bed 2, 1 of 2 given out."
    assert board.state(2, "medicines") == "open" and "1 of 2 given out" in board("what is holding bed 2")


def test_the_difference_is_told_at_once(board, hospital):
    hospital.order("ravi", hospital.entries[3]["id"])
    board("check the discharge board")
    assert board("the medicines for bed 2 are given").startswith("Written down: the medicines for bed 2, done. The hospital's system shows 0 of 1 given out.")


def test_the_page_shows_what_only_the_system_has(board, hospital):
    from AgentCore.hospital import discharge_screen
    from AgentCore.hospital.discharge_board import folder
    page = discharge_screen.PAGE.read_text(encoding="utf-8")
    assert ".bar .seen" in page and "unknown:" in page
    assert '"state": "seen"' in (folder() / "list.js").read_text(encoding="utf-8").replace('":"', '": "')


def test_a_no_is_stronger_than_the_system(board, hospital):
    """The blueprint's pharmacy case: "dispensed" in the system proves nothing at the bed."""
    hospital.give("ravi", hospital.order("ravi", hospital.entries[3]["id"]), at=None)
    board("check the discharge board")
    assert board.state(2, "medicines") == "seen"
    said = board("the nurse says the medicines for bed 2 are not given", after=10)
    assert said == "The medicines for bed 2 are open again here. The hospital's system still has it as done since 12 noon, so please have that checked. Next: pharmacy, the medicines."
    board("check the discharge board", after=10)
    assert board.state(2, "medicines") == "open"  # the same entry again changes nothing
    board("the medicines for bed 2 are given", after=5)
    assert board.state(2, "medicines") == "said"


def test_an_entry_from_before_a_no_never_confirms(board, hospital):
    hospital.give("ravi", hospital.order("ravi", hospital.entries[3]["id"]))
    board("check the discharge board")
    board("the nurse says the medicines for bed 2 are not given", after=10)
    board("the medicines for bed 2 are given", after=5)
    board("check the discharge board", after=5)
    assert board.state(2, "medicines") == "said" and not next(s for s in board.bed(2)["steps"] if s["id"] == "medicines")["in_system"]


def test_the_doctor_stops_what_the_system_has(board):
    board("bed 2 cannot go home")
    assert board.bed(2)["state"] == "in" and board("what is holding bed 2").startswith("The hospital's system has a discharge entry for bed 2, but the discharge was stopped here.")


def test_a_later_discharge_entry_counts_again(board, hospital):
    board("bed 2 cannot go home")
    hospital.entry("ravi", "Discharge", "2026-12-23T12:30:00")
    board("check the discharge board", after=60)
    assert board.bed(2)["state"] == "held"


def test_admitted_again_after_the_discharge_entry(board, hospital):
    hospital.entry("ravi", "Admission", "2026-12-23T11:50:00")
    assert board("check the discharge board") == "From the hospital's system: the doctor's word for bed 2 is open again, the entry is gone."
    assert board.bed(2)["state"] == "in"


def test_who_has_left_with_steps_open(board, hospital):
    hospital.visits["v-ravi"]["period"]["end"] = "2026-12-23T12:05:00"
    said = board("check the discharge board", after=10)
    assert said.startswith("From the hospital's system: bed 2 has left, since 12:05 PM, with the summary, the medicines, the final bill") and board.bed(2)["state"] == "left"


def test_what_the_system_cannot_say_is_not_a_no(board, hospital):
    hospital.order("ravi", hospital.entries[3]["id"])
    hospital.no_dispensing = True
    assert board("check the discharge board") == "Nothing new in the hospital's system."


def test_a_time_in_the_future_is_not_believed(board, hospital):
    hospital.entry("asha", "Discharge", "2026-12-24T09:00:00")
    assert board("check the discharge board") == "Nothing new in the hospital's system."


def test_it_is_down_or_one_stay_cannot_be_read(board, hospital):
    hospital.broken.add("v-asha")
    assert board("check the discharge board") == "Nothing new in the hospital's system. I couldn't read bed 1."
    hospital.down, before = True, len(hospital.asked)
    assert board("check the discharge board") == "I couldn't read the hospital's system: could not reach the hospital system (ConnectionError). Nothing has changed." and not board.last.ok
    assert len(hospital.asked) == before + 1


def test_who_pays(board):
    assert board("bed 2 is insured") == "Written down for bed 2: insured." and board.bed(2)["payer"] == "insurer"
    assert board("bed 2 pays cash") == "Written down for bed 2: pays themselves." and all(s["id"] != "insurer" for s in board.bed(2)["steps"])
    assert board("undo the last discharge change") == "Undone. Bed 2: insured."
    assert board("bed 1 is under ayushman bharat") == "Written down for bed 1: government scheme."


def test_undo_never_takes_back_what_was_read(board):
    board("the summary for bed 2 is ready")
    board("check the discharge board")
    assert board("undo the last discharge change").startswith("Undone. The summary for bed 2") and board.bed(2)["state"] == "held"
    assert board("undo the last discharge change") == "There is nothing to undo."


def test_invented_patients_are_not_looked_up(hospital):
    b = Board(hospital)
    assert "No discharge board is open" in b("check the discharge board")
    b("start the practice discharge board")
    assert "invented patients" in b("check the discharge board") and hospital.asked == []


def test_starting_again_asks_first(board):
    r = board.reg.run("start the discharge board from the hospital")
    assert "Say yes or no" in r.text and r.confirm().ok


def test_the_words_file_is_checked(tmp_path):
    from AgentCore.hospital import hospital_facts
    assert hospital_facts.read_words()["discharge"] == ["discharge"]
    (tmp_path / "w.yaml").write_text("admission: [Admission]\n")
    with pytest.raises(ValueError):
        hospital_facts.read_words(tmp_path / "w.yaml")


@pytest.mark.parametrize("bad", ["", "../Patient", "a/b", "x?y=1", "a" * 65])
def test_a_stay_is_asked_for_by_its_id_only(bad):
    with pytest.raises(fr.RefusedRequest):
        _client().encounter(bad)


# -- review of 8a1504f9 -------------------------------------------------------

def test_the_survey_never_prints_what_somebody_typed():
    from tools.hospital_survey import kind, word
    assert kind([{"text": "CT head, Asha Das, 14-03-1990, fall"}]) == kind({"coding": [{"display": "Call the son of Asha Das"}]}) == "(free text)"
    assert kind([{"coding": [{"system": "x", "code": "1", "display": "Discharge"}], "text": "Asha Das"}]) == "Discharge" and kind(None) == "(no kind)"
    assert kind({"coding": [{"code": "ab-12", "display": "Haemoglobin"}, {"system": "http://loinc.org", "code": "718-7"}]}) == "Haemoglobin"
    assert word("finished") == "finished" and word("Asha Das 98300") == "(something else)"


def test_the_doctors_no_is_kept_when_the_entry_was_not_read_yet(board, hospital):
    hospital.entry("asha", "Discharge", "2026-12-23T11:50:00")
    assert board("the doctor says bed 1 cannot go home", after=5) == "Written down: bed 1 isn't to go home."
    assert board("check the discharge board", after=5) == "Not the same: bed 1 isn't to go home, but there is a discharge entry."
    assert board.bed(1)["state"] == "in"


def test_the_nurses_no_is_kept_when_the_entry_was_not_read_yet(board, hospital):
    hospital.give("ravi", hospital.order("ravi", hospital.entries[3]["id"]))
    assert board("the nurse says the medicines for bed 2 are not given", after=5).startswith("Written down: the medicines for bed 2, not done.")
    assert board("check the discharge board", after=5) == "Not the same: the medicines for bed 2: open here, but there it is done."
    assert board.state(2, "medicines") == "open"


def test_a_no_does_not_start_the_waiting_time_again(board):
    board("the nurse says the medicines for bed 2 are not given", after=10)
    assert "the medicines (pharmacy, for 1 hour, late)" in board("what is holding bed 2", after=10)


def test_an_entry_without_a_time_never_beats_a_no(board, hospital):
    hospital.give("ravi", hospital.order("ravi", hospital.entries[3]["id"]), at=None)
    board("check the discharge board")
    board("the nurse says the medicines for bed 2 are not given", after=10)
    hospital.no_dispensing = True
    assert board("check the discharge board", after=5) == "Nothing new in the hospital's system."
    hospital.no_dispensing = False
    board("check the discharge board", after=5)
    assert board.state(2, "medicines") == "open"


def test_after_a_no_everything_must_be_given_out_again(board, hospital):
    entry = hospital.entries[3]["id"]
    first, second = hospital.order("ravi", entry), hospital.order("ravi", entry)
    hospital.give("ravi", first)
    board("the nurse says the medicines for bed 2 are not given", after=10)
    hospital.give("ravi", second, at="2026-12-23T12:20:00")
    board("check the discharge board", after=20)
    assert board.state(2, "medicines") == "open"
    assert "the medicines (pharmacy, for 1 hour 10 minutes, late, though the hospital has it as done)" in board("what is holding bed 2")
    hospital.give("ravi", first, at="2026-12-23T12:31:00")  # the old dispensing stays in the record
    board("check the discharge board", after=20)
    assert board.state(2, "medicines") == "seen"


def test_two_clocks(board, hospital):
    """The hospital's clock is 50 seconds ahead: its entry is older than the "no", though its time is later."""
    hospital.entry("asha", "Discharge", "2026-12-23T12:05:40")
    board("bed 1 cannot go home", after=5)
    board("check the discharge board", after=5)
    assert board.bed(1)["state"] == "in"


def test_no_answer_is_not_taken_back(board, hospital):
    hospital.give("ravi", hospital.order("ravi", hospital.entries[3]["id"]))
    board("check the discharge board")
    hospital.no_dispensing = True
    assert board("check the discharge board") == "Nothing new in the hospital's system." and board.state(2, "medicines") == "seen"


def test_an_entry_taken_back_leaves_what_a_person_said(board, hospital):
    hospital.give("ravi", hospital.order("ravi", hospital.entries[3]["id"]))
    board("check the discharge board")
    board("the family confirms the medicines for bed 2")
    assert board.state(2, "medicines") == "confirmed"
    hospital.dispensed.clear()
    board("check the discharge board")
    assert board.state(2, "medicines") == "said"
    assert "already written down" in board("the family confirms the medicines for bed 2")  # one word never counts twice
    assert board.state(2, "medicines") == "said"
    hospital.orders.clear()
    board("check the discharge board")
    assert board.state(2, "medicines") == "said"


def test_medicines_of_an_earlier_discharge_do_not_count(board, hospital):
    hospital.give("ravi", hospital.order("ravi", hospital.entries[3]["id"]), at="2026-12-23T11:30:00")
    hospital.entry("ravi", "Admission", "2026-12-23T11:50:00")
    hospital.entry("ravi", "Discharge", "2026-12-23T15:00:00")
    board("check the discharge board", after=200)
    assert board.bed(2)["state"] == "held" and board.state(2, "medicines") == "open"


def test_cleaned_after_an_earlier_leaving_does_not_count(board, hospital):
    period = hospital.visits["v-ravi"]["period"]
    period["end"] = "2026-12-23T12:05:00"
    board("check the discharge board", after=10)
    board("bed 2 is clean", after=10)
    assert board.bed(2)["state"] == "empty"
    del period["end"]
    board("check the discharge board", after=10)
    assert board.bed(2)["state"] == "held"
    period["end"] = "2026-12-23T12:40:00"
    board("check the discharge board", after=20)
    assert board.bed(2)["state"] == "left" and board.state(2, "clean") == "open"
    board("bed 2 is clean", after=10)
    assert board.bed(2)["state"] == "empty"


def test_a_stay_closed_by_mistake(board, hospital):
    hospital.visits["v-ravi"]["period"]["end"] = "2026-12-23T12:05:00"
    board("check the discharge board", after=10)
    assert board("bed 2 has not left").startswith("Written down: bed 2 is still here. The hospital's system still has it as done since 12:05 PM")
    board("check the discharge board", after=10)
    assert board.bed(2)["state"] == "held" and board("bed 1 is still here") == "Written down: bed 1 is still here."


def test_undo_of_a_no(board, hospital):
    hospital.entry("asha", "Discharge", "2026-12-23T11:50:00")
    board("bed 1 cannot go home")
    board("check the discharge board")
    assert board("undo the last discharge change") == "Undone. The doctor's word for bed 1: I no longer count that as a no."
    assert board.bed(1)["state"] == "held"


def test_the_day_is_told_when_it_was_not_today(hospital):
    hospital.entries[3]["period"]["start"] = "2026-12-22T09:15:00"
    b = Board(hospital)
    assert "bed 2 may go home, since 9:15 AM yesterday." in b("start the discharge board from the test hospital")
    hospital.entries[3]["period"]["start"] = "2026-12-21T09:15:00"
    assert "since 9:15 AM on 21 December." in b("check the discharge board")


@pytest.mark.parametrize("further", [f"{BASE}/%2e%2e/%2e%2e/rest/v1/user", f"{BASE}/%252e%252e/rest", f"{BASE}/..;/..;/rest/v1/user", f"{BASE}/%2e%2e;x=1/rest"])
def test_a_hidden_way_out_of_the_system(further):
    with pytest.raises(fr.ReadFailed):
        _reader(_page(1, further), _page(2)).pages("Encounter", {}, 100)


def test_pages_that_never_end():
    again = _page(1, f"{BASE}?p=2")
    with pytest.raises(fr.ReadFailed, match="come to an end"):
        _reader(*[again] * 5).pages("Encounter", {}, 1000)
    with pytest.raises(fr.ReadFailed, match="come to an end"):
        _reader(*[{"resourceType": "Bundle", "link": [{"relation": "next", "url": f"{BASE}?p={n}"}]} for n in range(200)]).pages("Encounter", {}, 1000)


def test_a_stay_on_two_pages_is_one_bed():
    assert len(_reader(_page(1, f"{BASE}?p=2"), _page(1, f"{BASE}?p=3"), _page(2)).pages("Encounter", {}, 100)) == 2


def test_entries_made_by_mistake_do_not_count(hospital):
    hospital.entries[3]["status"] = "entered-in-error"
    b = Board(hospital)
    b("start the discharge board from the test hospital")
    assert b.bed(2)["state"] == "in"


@pytest.mark.parametrize("part,ordered,out", [({"text": "Partial Fill"}, None, (1,)), ({"coding": [{"code": "FFP"}]}, None, (1,)), (None, 30, (10,)), (None, 30, (10, 10))])
def test_a_part_of_a_medicine_is_not_the_medicine(board, hospital, part, ordered, out):
    order = hospital.order("ravi", hospital.entries[3]["id"])
    if ordered:
        hospital.orders[-1]["dispenseRequest"] = {"quantity": {"value": ordered}}
    for n in out:
        hospital.give("ravi", order)
        hospital.dispensed[-1].update({"quantity": {"value": n}} if ordered else {}, **({"type": part} if part else {}))
    board("check the discharge board")
    assert board.state(2, "medicines") == "open"
    if ordered:
        hospital.give("ravi", order)
        hospital.dispensed[-1]["quantity"] = {"value": 20}
        board("check the discharge board")
        assert board.state(2, "medicines") == "seen"


@pytest.mark.parametrize("odd", [["a list"], {"resourceType": "Encounter", "id": "v-ravi", "subject": {"reference": "Patient/ravi"}, "period": "today"}])
def test_an_odd_answer_is_a_failed_reading(board, hospital, odd):
    hospital.visits["v-ravi"] = odd
    hospital.broken.add("v-asha")
    real = hospital.request
    hospital.request = lambda m, url, params=None, **kw: FakeResponse(200, odd) if url.endswith("/v-ravi") else real(m, url, params, **kw) if "/v-" in url else FakeResponse(200, {"resourceType": "Bundle", "entry": [None, {"resource": None}]})
    said = board("check the discharge board")
    assert not board.last.ok and "skill failed" not in said and "Error" not in said


@pytest.mark.parametrize("ordered,out", [
    ({"value": 30, "unit": "tablet"}, {"value": 10}), ({"value": 30}, {"value": 10, "unit": "tablet"}), ({"value": 30, "unit": "tablet", "code": "TAB"}, {"value": 10, "unit": "tablet"}),
    ({"value": 30, "unit": "tablet"}, {"value": 10, "unit": "Tablets"}), ({"value": 30, "unit": "tablet"}, {"value": 10, "unit": "tablet"}),
])
def test_a_part_is_a_part_however_the_unit_is_written(board, hospital, ordered, out):
    order = hospital.order("ravi", hospital.entries[3]["id"])
    hospital.orders[-1]["dispenseRequest"] = {"quantity": ordered}
    hospital.give("ravi", order)
    hospital.dispensed[-1]["quantity"] = out
    board("check the discharge board")
    assert board.state(2, "medicines") == "open"
    hospital.give("ravi", order)
    hospital.dispensed[-1]["quantity"] = {**out, "value": 20}
    board("check the discharge board")
    assert board.state(2, "medicines") == "seen"


def test_tablets_and_strips_are_no_answer(board, hospital):
    order = hospital.order("ravi", hospital.entries[3]["id"])
    hospital.orders[-1]["dispenseRequest"] = {"quantity": {"value": 10, "unit": "tablet"}}
    hospital.give("ravi", order)
    hospital.dispensed[-1]["quantity"] = {"value": 1, "unit": "strip"}
    assert board("check the discharge board") == "Nothing new in the hospital's system." and board.state(2, "medicines") == "open"
    hospital.order("ravi", hospital.entries[3]["id"])  # and this one was clearly not given
    assert "0 of 2 given out" in board("check the discharge board")


def test_given_out_a_minute_after_a_no_does_not_block_the_next(board, hospital):
    order = hospital.order("ravi", hospital.entries[3]["id"])
    board("the nurse says the medicines for bed 2 are not given", after=10)
    hospital.give("ravi", order, at="2026-12-23T12:11:00")
    hospital.give("ravi", order, at="2026-12-23T12:28:00")
    board("check the discharge board", after=30)
    assert board.state(2, "medicines") == "seen"
