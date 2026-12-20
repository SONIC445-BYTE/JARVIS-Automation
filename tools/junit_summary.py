"""Print a Markdown summary of a pytest JUnit XML report.

Used by .github/workflows/windows-tests.yml to put exact counts and every
failing/erroring test, named individually, on the CI run's summary page --
so a reviewer can read real numbers instead of trusting a report about them.

Usage: python tools/junit_summary.py junit.xml
"""
import sys
import xml.etree.ElementTree as ET


def summarise(path: str) -> str:
    root = ET.parse(path).getroot()
    counts = {"passed": 0, "failed": 0, "error": 0, "skipped": 0}
    problems = []
    for case in root.iter("testcase"):
        test_id = f"{case.get('classname')}::{case.get('name')}"
        outcome = "passed"
        detail = ""
        for kind in ("failure", "error", "skipped"):
            el = case.find(kind)
            if el is not None:
                outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[kind]
                detail = (el.get("message") or "").strip().splitlines()[0:1]
                detail = detail[0][:200] if detail else ""
                break
        counts[outcome] += 1
        if outcome in ("failed", "error"):
            problems.append((outcome, test_id, detail))

    lines = ["## Windows test results", ""]
    lines.append(
        f"**{counts['passed']} passed, {counts['failed']} failed, "
        f"{counts['error']} errors, {counts['skipped']} skipped**"
    )
    if problems:
        lines += ["", "| Outcome | Test | First line of message |", "|---|---|---|"]
        for outcome, test_id, detail in problems:
            safe = detail.replace("|", "\\|")
            lines.append(f"| {outcome} | `{test_id}` | {safe} |")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summarise(sys.argv[1]))
