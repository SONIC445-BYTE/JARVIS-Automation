"""tools/junit_summary.py is the CI regression gate: if it silently passed a
new failure, or failed on a clean run, every later phase's verification
would be wrong. These pin its behaviour on small hand-written reports."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))

import junit_summary  # noqa: E402

REPORT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite name="pytest">
  <testcase classname="tests.test_a.TestA" name="test_ok"/>
  <testcase classname="tests.test_a.TestA" name="test_known"><failure message="known boom">x</failure></testcase>
  <testcase classname="tests.test_a.TestA" name="test_new"><failure message="new boom&#10;second line">x</failure></testcase>
  <testcase classname="tests.test_a.TestA" name="test_both"><failure message="f">x</failure><error message="teardown">y</error></testcase>
  <testcase classname="tests.test_a.TestA" name="test_skip"><skipped message="no key"/></testcase>
  <testcase classname="" name="tests.test_broken"><error message="collection failure"/></testcase>
</testsuite></testsuites>
"""


def _write(tmp_path, text, name="r.xml"):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return str(p)


def test_counts_failure_and_teardown_error_separately_like_pytest(tmp_path):
    counts, problems = junit_summary.parse(_write(tmp_path, REPORT))
    assert counts == {"passed": 1, "failed": 3, "error": 2, "skipped": 1}
    assert problems["tests.test_a.TestA::test_new"] == ("failed", "new boom")
    assert "::tests.test_broken" in problems


def test_gate_fails_on_a_failure_not_in_the_baseline(tmp_path, capsys):
    base = _write(tmp_path, "# comment\ntests.test_a.TestA::test_known\ntests.test_a.TestA::test_both\n::tests.test_broken\n", "b.txt")
    code = junit_summary.main([_write(tmp_path, REPORT), "--baseline", base])
    out = capsys.readouterr().out
    assert code == 1
    assert "1 new failure(s)" in out
    assert "tests.test_a.TestA::test_new" in out


def test_gate_passes_when_every_failure_is_known(tmp_path):
    base = _write(tmp_path, "\n".join([
        "tests.test_a.TestA::test_known", "tests.test_a.TestA::test_new",
        "tests.test_a.TestA::test_both", "::tests.test_broken"]), "b.txt")
    assert junit_summary.main([_write(tmp_path, REPORT), "--baseline", base]) == 0


def test_baseline_entries_that_now_pass_are_listed(tmp_path, capsys):
    base = _write(tmp_path, "\n".join([
        "tests.test_a.TestA::test_known", "tests.test_a.TestA::test_new",
        "tests.test_a.TestA::test_both", "::tests.test_broken",
        "tests.test_a.TestA::test_ok"]), "b.txt")
    assert junit_summary.main([_write(tmp_path, REPORT), "--baseline", base]) == 0
    assert "now passing" in capsys.readouterr().out


def test_missing_or_broken_report_fails_the_gate(tmp_path, capsys):
    assert junit_summary.main([str(tmp_path / "absent.xml")]) == 1
    assert junit_summary.main([_write(tmp_path, "<not xml")]) == 1
    assert "No usable JUnit report" in capsys.readouterr().out


def test_without_baseline_it_only_summarises(tmp_path):
    assert junit_summary.main([_write(tmp_path, REPORT)]) == 0


def test_committed_baseline_has_only_well_formed_ids():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "known_failures_windows.txt")
    ids = junit_summary.load_baseline(path)
    # Empty is allowed (v3.22: no known failures); any entry must be an ID.
    assert all("::" in i for i in ids)


def test_min_tests_floor_fails_a_collapsed_run(tmp_path, capsys):
    empty = _write(tmp_path, "<testsuites><testsuite name='pytest'/></testsuites>", "empty.xml")
    base = _write(tmp_path, "", "b.txt")
    assert junit_summary.main([empty, "--baseline", base]) == 0  # no floor: the old blind spot
    assert junit_summary.main([empty, "--baseline", base, "--min-tests", "1"]) == 1
    assert "below the floor" in capsys.readouterr().out


def test_min_tests_floor_counts_failures_and_errors_but_not_skips(tmp_path):
    # REPORT ran 1 pass + 3 failures + 2 errors = 6 (the skip doesn't count)
    assert junit_summary.main([_write(tmp_path, REPORT), "--min-tests", "6"]) == 0
    assert junit_summary.main([_write(tmp_path, REPORT), "--min-tests", "7"]) == 1
