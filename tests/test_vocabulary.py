"""The word list lives on the PC and refreshes itself; trouble online never harms it."""
import hashlib
import json
from unittest import mock

import pytest

from AgentCore import permissions
from AgentCore import vocabulary as v

WEEK = 8 * 24 * 3600


def _list(made, extra=()):
    words = [{"word": w, "kind": "medicine", "known": 1} for w in ("paracetamol", "ceftriaxone", "metformin", *extra)]
    words += [{"word": "tuberculosis", "kind": "condition", "known": 1}, {"word": "Jhargram", "kind": "place", "known": 1}]
    words += [{"word": "filler" + "abcdefghij"[i // 100] + "abcdefghij"[i // 10 % 10] + "abcdefghij"[i % 10], "kind": "condition", "known": 0}
              for i in range(1000)]
    return json.dumps({"made": made, "words": words}).encode()


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("JARVIS_WORDS_DIR", str(tmp_path / "words"))
    monkeypatch.delenv("JARVIS_WORDS_UPDATE", raising=False)
    permissions.choose("words", "auto")  # what happens after permission; asking for it: test_permissions.py
    return tmp_path / "words"


def _online(raw, made, sha=None):
    latest = json.dumps({"made": made, "sha256": sha or hashlib.sha256(raw).hexdigest()}).encode()
    return mock.patch.object(v, "_fetch", side_effect=lambda name, limit: latest if name == "latest.json" else raw)


def test_it_works_before_any_internet():
    have = v.words()
    assert have["ceftriaxone"] == "medicine" and have["jhargram"] == "place" and have["swasthya sathi"] == "scheme"
    assert len(have) > 5000


def test_a_newer_list_is_used_and_the_old_one_kept(home):
    with _online(_list("2098-01-01"), "2098-01-01"):
        assert "2098-01-01" in v.refresh(now=0)
    with _online(_list("2099-01-01", ["newdrugomab"]), "2099-01-01"):
        assert v.refresh(now=100) == "looked this week"
        assert "2099-01-01" in v.refresh(now=WEEK)
    assert "newdrugomab" in v.words() and (home / "previous.json").exists()


@pytest.mark.parametrize("raw,made,sha", [
    (_list("2099-01-01"), "2099-01-01", "0" * 64),           # changed on the way
    (b'{"made":"2099-01-01","words":[]}', "2099-01-01", None),
    (b"<html>login to hotel wifi</html>", "2099-01-01", None),
    (_list("2099-01-01").replace(b"filleraaa", b"x; rm -rf"), "2099-01-01", None),
    (_list("2099-01-01").replace(b"ceftriaxone", b"ceftriaxonx"), "2099-01-01", None),
    (_list("2098-01-01"), "2099-01-01", None),
    (_list("2099-01-01").replace(b'"known": 1}', b'"known": 1, "as": ["$(run me)"]}'), "2099-01-01", None),
], ids=["changed on the way", "empty", "a wifi login page", "a strange word", "a missing medicine", "wrong date", "a strange sound"])
def test_a_bad_list_is_never_used(raw, made, sha):
    before = v.words()
    with _online(raw, made, sha):
        assert "damaged" in v.refresh(now=0)
    assert v.words() == before


def test_an_older_list_never_replaces_a_newer_one():
    with _online(_list("2001-01-01"), "2001-01-01"):
        assert "already the newest" in v.refresh(now=0)


def test_no_internet_is_not_a_problem_and_it_tries_again_next_time():
    with mock.patch.object(v, "_fetch", side_effect=ConnectionError):
        assert "kept the present list" in v.refresh(now=0)
    with _online(_list("2099-01-01"), "2099-01-01"):
        assert "new list" in v.refresh(now=60)


def test_a_damaged_file_on_disk_falls_back(home):
    with _online(_list("2099-01-01"), "2099-01-01"):
        v.refresh(now=0)
    (home / "medical_words.json").write_text("{half")
    assert v.words()["ceftriaxone"] == "medicine"


def test_your_own_words_survive_every_update(home):
    home.mkdir(parents=True)
    (home / "my_words.txt").write_text("# mine\n[medicine]\nJhargramycin\n[place]\nWard Seven\n", encoding="utf-8")
    with _online(_list("2099-01-01"), "2099-01-01"):
        v.refresh(now=0)
    assert v.words()["jhargramycin"] == "medicine" and v.words()["ward seven"] == "place"


def test_it_can_be_switched_off(monkeypatch):
    monkeypatch.setenv("JARVIS_WORDS_UPDATE", "0")
    with mock.patch.object(v, "_fetch") as fetch:
        assert v.refresh(now=0) == "off"
    fetch.assert_not_called()


def test_only_two_fixed_files_are_asked_for_and_nothing_is_sent():
    answer = mock.MagicMock(status_code=200)
    answer.__enter__.return_value = answer
    answer.iter_content.return_value = [b"{}"]
    with mock.patch("requests.get", return_value=answer) as get:
        v.refresh(now=0)
    for call in get.call_args_list:
        assert call.args[0].startswith(v.ADDRESS) and "?" not in call.args[0]
        assert not set(call.kwargs) & {"params", "data", "json", "headers", "cookies"} and call.kwargs["allow_redirects"] is False


def test_nothing_on_the_list_would_be_awful_to_hear_aloud():
    # JARVIS reads its guesses out: "did you say ...?", perhaps beside a patient.
    assert not [w for w in v.words() if v.NEVER.search(w)]
    for bad in ("self-murder", "suicide", "wuhan pneumonia", "killing oneself", "numbskull", "dimwit", "beheading", "decapitation", "execution", "nymphomania"):
        assert v.NEVER.search(bad)


def test_everyday_illness_words_are_not_listened_for():
    heard = v.listen_for()
    assert not {"freezing", "bleeding", "stress", "homelessness"} & set(heard)
    assert {"dengue", "pneumothorax", "appendicitis", "cirrhosis", "typhoid"} <= set(heard)


def test_a_list_with_text_for_a_number_is_refused():
    assert v.check(_list("2099-01-01").replace(b'"known": 1}', b'"known": "x"}')) is None


def test_two_lists_on_one_day_are_both_seen():
    with _online(_list("2099-01-01T03:00"), "2099-01-01T03:00"):
        v.refresh(now=0)
    with _online(_list("2099-01-01T09:30", ["laterdrug"]), "2099-01-01T09:30"):
        v.refresh(now=WEEK)
    assert "laterdrug" in v.words()


@pytest.mark.parametrize("heard,good", [("docs a fill-in", True), ("'em faustina", True), ("al-quran niamh chloride", True), ("a[unk]", False), ('say "x"', False), ("7 days", False), ("ab", False)])
def test_the_models_own_words_may_have_a_hyphen(heard, good):
    """Run 51250371533: "fill-in" (heard for aminophylline) made the whole list be refused."""
    data = {"made": "2026-12-23", "words": [{"word": w, "kind": "medicine"} for w in (*v._MUST_HAVE, *(f"madeup{'abcdefghij'[i // 100]}{'abcdefghij'[i // 10 % 10]}{'abcdefghij'[i % 10]}" for i in range(1000)))]}
    data["words"][0]["as"] = [heard]
    assert (v.check(json.dumps(data).encode()) is not None) is good


@pytest.mark.parametrize("said", ["Delhi", "Orissa", "pondicherry", "Kerala"])
def test_the_usual_name_of_a_state_works(said):  # review F5 of 6899ab8b
    assert sum(a["kind"] == "place" for a in v.listen_for(said).values()) > sum(a["kind"] == "place" for a in v.listen_for("nowhere").values())


def test_everyday_things_are_not_asked_about():  # review N4
    assert not {"feather", "silver", "dressing", "cosmetics", "chocolate"} & set(v.listen_for())
    assert {"oxygen", "aspirin", "insulin", "iodine"} <= set(v.listen_for())
