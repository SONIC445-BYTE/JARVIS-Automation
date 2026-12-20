"""Summarise a pytest JUnit XML report, and optionally gate on a baseline.

Used by .github/workflows/windows-tests.yml to put exact counts and every
failing/erroring test, named individually, on the CI run's summary page --
so a reviewer reads real numbers instead of trusting a report about them.

With --baseline FILE (one test ID per line, '#' comments allowed), the exit
code becomes the regression gate: 1 if any test fails or errors that is NOT
in the baseline, else 0. Known failures stay visible in the summary but do
not turn CI red; a baseline entry that now passes is listed as "now passing"
so the baseline can be shrunk deliberately, never silently.

Test ID format: "<classname>::<name>" exactly as in the JUnit XML, e.g.
  AgentCore.level6.tests.test_sandbox.TestSandbox::test_run_plan
  ::tests.test_install_confirmation_flow        (a collection error)

With --min-tests N, the gate also fails if fewer than N tests ran
(passed + failed + errors, skips excluded): a collapsed run -- an empty
report, a crashed collection -- must not read as "0 new failures".

Usage:
  python tools/junit_summary.py junit.xml [--title TEXT] [--baseline FILE] [--min-tests N]
"""
import argparse
import sys
import xml.etree.ElementTree as ET

# pytest's own vocabulary; a case may carry more than one (e.g. a failure in
# the test plus an error in teardown) and pytest counts each.
_KINDS = (("failure", "failed"), ("error", "error"), ("skipped", "skipped"))


def _first_line(el) -> str:
    msg = (el.get("message") or "").strip()
    return msg.splitlines()[0][:200] if msg else ""


def parse(path: str):
    root = ET.parse(path).getroot()
    counts = {"passed": 0, "failed": 0, "error": 0, "skipped": 0}
    problems = {}  # test id -> (outcome, first line)
    for case in root.iter("testcase"):
        test_id = f"{case.get('classname') or ''}::{case.get('name')}"
        outcomes = []
        for tag, outcome in _KINDS:
            for el in case.findall(tag):
                outcomes.append((outcome, _first_line(el)))
        if not outcomes:
            counts["passed"] += 1
            continue
        for outcome, detail in outcomes:
            counts[outcome] += 1
            if outcome in ("failed", "error") and test_id not in problems:
                problems[test_id] = (outcome, detail)
    return counts, problems


def load_baseline(path: str) -> set:
    ids = set()
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                ids.add(line)
    return ids


def render(title, counts, problems, baseline=None) -> str:
    lines = [f"## {title}", ""]
    lines.append(
        f"**{counts['passed']} passed, {counts['failed']} failed, "
        f"{counts['error']} errors, {counts['skipped']} skipped**"
    )
    if baseline is not None:
        new = sorted(t for t in problems if t not in baseline)
        fixed = sorted(t for t in baseline if t not in problems)
        lines += ["", f"Regression gate: **{len(new)} new failure(s)** "
                      f"against a baseline of {len(baseline)} known failure(s)."]
        if new:
            lines += ["", "### New failures (not in the baseline)", ""]
            lines += [f"- `{t}` — {problems[t][1]}" for t in new]
        if fixed:
            lines += ["", "### Baseline entries now passing (shrink the baseline on purpose)", ""]
            lines += [f"- `{t}`" for t in fixed]
    if problems:
        lines += ["", "### All failures and errors", "",
                  "| Outcome | Test | Known | First line of message |", "|---|---|---|---|"]
        for test_id, (outcome, detail) in sorted(problems.items()):
            known = "" if baseline is None else ("yes" if test_id in baseline else "**NEW**")
            safe = detail.replace("|", "\\|")
            lines.append(f"| {outcome} | `{test_id}` | {known} | {safe} |")
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("junit")
    ap.add_argument("--title", default="Test results")
    ap.add_argument("--baseline")
    ap.add_argument("--min-tests", type=int, default=0)
    args = ap.parse_args(argv)
    try:
        counts, problems = parse(args.junit)
    except (OSError, ET.ParseError) as e:
        # No report means the test step itself broke: that is a failure, not
        # a pass, and it must say why.
        print(f"## {args.title}\n\n**No usable JUnit report** at `{args.junit}`: {e}")
        return 1
    baseline = load_baseline(args.baseline) if args.baseline else None
    print(render(args.title, counts, problems, baseline))
    ran = counts["passed"] + counts["failed"] + counts["error"]
    if ran < args.min_tests:
        print(f"\n**Gate failed: only {ran} tests ran, below the floor of {args.min_tests}.**")
        return 1
    if baseline is not None:
        return 1 if any(t not in baseline for t in problems) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
