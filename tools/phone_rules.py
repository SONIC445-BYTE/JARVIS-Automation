"""Writes phone/web/rules.js: the patient gate (AgentCore/stays_here.py) and the rule about medical
facts (AgentCore/clinical_fact_guard.py) for the phone app, with their own words and patterns, so that
there is one set of rules and not two. phone/web/gate.js works with it; tests/test_phone_rules.py
compares the answers of both sides. The file is made at every build and not kept in git.

    python tools/phone_rules.py
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

WORD, EDGE = r"[\p{L}\p{N}_]", None
EDGE = rf"(?:(?<={WORD})(?!{WORD})|(?<!{WORD})(?={WORD}))"
_CLASS = {"w": r"\p{L}\p{N}_", "d": r"\p{Nd}", "s": r"\s"}


def to_js(pattern: str) -> str:
    """A Python pattern as one for JavaScript's `u` flag, where \\w, \\d and \\b also know Hindi and Bengali letters."""
    p = pattern.replace(r"[^\W\d_]", r"\p{L}").replace("(?P<", "(?<")
    out, i, inside = "", 0, False
    while i < len(p):
        c = p[i]
        if c == "\\":
            n = p[i + 1]
            i += 2
            if n == "p" and p[i] == "{":
                out += "\\p"
            elif n in "wd":
                out += _CLASS[n] if inside else f"[{_CLASS[n]}]"
            elif n == "W" and not inside:
                out += r"[^\p{L}\p{N}_]"
            elif n == "D" and not inside:
                out += r"\P{Nd}"
            elif n == "b" and not inside:
                out += EDGE
            elif n in "sStnr" or n in "^$\\.*+?()[]{}|/" or (n == "-" and inside):
                out += "\\" + n
            elif n.isalnum():
                raise ValueError(f"no rule for \\{n} in {pattern[:80]}")
            else:
                out += n  # an escape that JavaScript doesn't take, as in "\ "
            continue
        if c == "[" and not inside:
            inside = True
        elif c == "]" and inside:
            inside = False
        elif c == "[":
            c = "\\["
        out += c
        i += 1
    return out


def rules() -> dict:
    from AgentCore import clinical_fact_guard as facts
    from AgentCore import stays_here as gate
    from AgentCore.privacy_gateway import lexicon
    v = gate._version()

    def one(p):
        p = p if isinstance(p, str) else p.pattern
        return to_js(p)
    return {
        "always": [one(p) for p in gate._ALWAYS], "near": [one(p) for p in gate._NEXT_TO_MEDICINE], "illness": one(gate._ILLNESS),
        "body": to_js(rf"\b(?:{gate._BODY}|{gate._ALSO})\b"), "script": one(gate._HEALTH_SCRIPT), "ofSomebody": one(gate._SAID_OF_SOMEBODY),
        "medicalWord": one(gate._MEDICAL_WORD), "noName": one(gate._NO_NAME), "sharedEnding": one(gate._SHARED_ENDING), "town": one(gate._THE_TOWN), "everydayEnding": sorted(gate.everyday_endings(gate._version())), "knownScript": sorted(gate._KNOWN_SCRIPT),
        "known": " ".join(sorted(gate._known(v))), "health": "|".join(sorted(gate._health(v))),
        "terms": one(lexicon._CLINICAL_PATTERN), "weights": {t: w for t, w in lexicon.CLINICAL_TERMS.items() if w >= lexicon.MEDIUM and t != "ward"},
        "strong": [one(p) for _, p in facts._STRONG], "specific": one(facts._SPECIFIC), "ambiguous": one(facts._AMBIGUOUS), "suffix": one(facts._DRUG_SUFFIX),
        "cues": one(facts._CUES), "number": one(facts._NUMBER), "units": one(facts._CLINICAL_UNITS),
        "scriptStrong": one(facts._SCRIPT_STRONG), "scriptTerm": one(facts._SCRIPT_TERM), "scriptCues": one(facts._SCRIPT_CUES), "scriptUnits": one(facts._SCRIPT_UNITS), "scriptEveryday": one(facts._SCRIPT_EVERYDAY)}


def main() -> None:
    text = json.dumps(rules(), ensure_ascii=False).replace("\u2028", "").replace("\u2029", "")
    (ROOT / "phone" / "web" / "rules.js").write_text("/* made by tools/phone_rules.py */\n(typeof window === 'undefined' ? globalThis : window).JarvisRules = " + text + ";\n", encoding="utf-8")
    print(f"rules.js: {len(text) // 1024} KB")


if __name__ == "__main__":
    main()
