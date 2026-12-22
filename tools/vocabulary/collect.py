"""Builds JARVIS's list of medical words and local names from public sources.

  python tools/vocabulary/collect.py --previous old.json --out medical_words.json

Runs on GitHub once a week, never on a hospital PC. The list is SPELLINGS ONLY:
no dose, no use, no warning. JARVIS may use it to ask "did you say ceftriaxone?"
and for nothing else.

Sources
  RxNorm (US National Library of Medicine, prescribable set): ingredient names.
  Wikidata (CC0): international and Indian names, Hindi and Bengali spellings,
  conditions, places in West Bengal. Anyone can edit Wikidata, so a medicine from
  there must carry both a WHO name and an ATC code, or also be in RxNorm.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

AGENT = "JARVIS-Automation vocabulary builder (https://github.com/SONIC445-BYTE/JARVIS-Automation)"
RXNORM = "https://rxnav.nlm.nih.gov/REST/Prescribe/allconcepts.json?tty=IN"
WIKIDATA = "https://query.wikidata.org/sparql"
NAMES = """OPTIONAL { ?item rdfs:label ?hi FILTER(LANG(?hi) = "hi") } OPTIONAL { ?item rdfs:label ?bn FILTER(LANG(?bn) = "bn") }"""
MEDICINES = f"""SELECT ?en (SAMPLE(?inn_) AS ?inn) (SAMPLE(?atc_) AS ?atc) (SAMPLE(?hi) AS ?hindi) (SAMPLE(?bn) AS ?bengali) (MAX(?n) AS ?known) WHERE {{
  ?item wdt:P267 ?atc_ ; rdfs:label ?en ; wikibase:sitelinks ?n . FILTER(LANG(?en) = "en")
  OPTIONAL {{ ?item wdt:P2275 ?inn_ FILTER(LANG(?inn_) = "en") }} {NAMES} }} GROUP BY ?item ?en"""
CONDITIONS = f"""SELECT ?en (SAMPLE(?hi) AS ?hindi) (SAMPLE(?bn) AS ?bengali) (MAX(?n) AS ?known) WHERE {{
  ?item wdt:P494 ?icd ; rdfs:label ?en ; wikibase:sitelinks ?n . FILTER(LANG(?en) = "en" && ?n >= 8) {NAMES} }} GROUP BY ?item ?en"""
PLACES = f"""SELECT ?en (SAMPLE(?hi) AS ?hindi) (SAMPLE(?bn) AS ?bengali) (MAX(?n) AS ?known) WHERE {{
  ?item wdt:P131+ wd:Q1356 ; wdt:P31/wdt:P279* wd:Q486972 ; rdfs:label ?en ; wikibase:sitelinks ?n .
  FILTER(LANG(?en) = "en" && ?n >= 3) {NAMES} }} GROUP BY ?item ?en"""
DISTRICTS = f"""SELECT ?en (SAMPLE(?hi) AS ?hindi) (SAMPLE(?bn) AS ?bengali) (MAX(?n) AS ?known) WHERE {{
  ?item wdt:P131 wd:Q1356 ; rdfs:label ?en ; wikibase:sitelinks ?n . FILTER(LANG(?en) = "en" && ?n >= 5) {NAMES} }} GROUP BY ?item ?en"""

#: One word or a short name in plain letters. Nothing else gets in.
PLAIN = re.compile(r"[A-Za-z][A-Za-z'\-]{2,29}(?: [A-Za-z][A-Za-z'\-]{1,29}){0,2}")
OWN_SCRIPT = {"hi": re.compile(r"[\u0900-\u097f\u200c\u200d .\-]{2,60}"), "bn": re.compile(r"[\u0980-\u09ff\u0964\u200c\u200d .\-]{2,60}")}
#: If one of these is missing, a source broke. Better last week's list than this one.
MUST_HAVE = {"medicine": ["paracetamol", "acetaminophen", "ceftriaxone", "metformin", "salbutamol", "furosemide", "amoxicillin"],
             "condition": ["pneumonia", "tuberculosis", "malaria"], "place": ["jhargram", "bankura", "kharagpur"]}


def get(url: str, tries: int = 4) -> dict:
    for n in range(tries):
        try:
            ask = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"})
            with urllib.request.urlopen(ask, timeout=120) as r:
                return json.load(r)
        except Exception as e:
            if n == tries - 1:
                raise
            print(f"retry after {type(e).__name__}", file=sys.stderr)
            time.sleep(20 * (n + 1))
    raise AssertionError


def wikidata(query: str) -> list[dict]:
    rows = get(WIKIDATA + "?" + urllib.parse.urlencode({"query": query, "format": "json"}))["results"]["bindings"]
    time.sleep(3)
    return [{k: v["value"] for k, v in r.items()} for r in rows]


def clean(name: str) -> str:
    name = " ".join(name.split())
    return name if PLAIN.fullmatch(name) else ""


def build(rxnorm: list[str], medicines: list[dict], conditions: list[dict], places: list[dict]) -> list[dict]:
    words: dict[tuple[str, str], dict] = {}

    def add(kind: str, name: str, row: dict | None = None):
        name = clean(name)
        if not name:
            return
        name = name if kind == "place" else name.lower()
        w = words.setdefault((kind, name.lower()), {"word": name, "kind": kind, "known": 0})
        row = row or {}
        w["known"] = max(w["known"], int(row.get("known", 0)))
        for key, long in (("hi", "hindi"), ("bn", "bengali")):
            if OWN_SCRIPT[key].fullmatch(row.get(long, "")):
                w[key] = row[long]
    official = {clean(n).lower() for n in rxnorm} - {""}
    for r in medicines:
        for name in {r["en"], r.get("inn", "")}:
            if clean(name).lower() in official or (r.get("inn") and r.get("atc")):
                add("medicine", name, r)
    for name in official:
        if " " not in name:  # "grass pollen extract" is not something a doctor dictates
            add("medicine", name)
    for r in conditions:
        add("condition", r["en"], r)
    for r in places:
        add("place", re.sub(r"(?i) (?:district|division|subdivision)$", "", r["en"]), r)
    return [words[k] for k in sorted(words)]


def problems(words: list[dict], before: list[dict]) -> list[str]:
    """Why this list must not replace the last one."""
    out = []
    for kind, must in MUST_HAVE.items():
        now = {w["word"].lower() for w in words if w["kind"] == kind}
        old = {w["word"].lower() for w in before if w["kind"] == kind}
        out += [f"{kind}: {m} is missing" for m in must if m not in now]
        if old and len(now & old) < 0.95 * len(old):
            out.append(f"{kind}: {len(old - now)} of {len(old)} words would disappear")
        if old and len(now - old) > 0.25 * len(old):
            out.append(f"{kind}: {len(now - old)} new words at once, on top of {len(old)}")
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--previous")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    before = json.loads(Path(args.previous).read_text(encoding="utf-8"))["words"] if args.previous and Path(args.previous).exists() else []
    rx = [c["name"] for c in get(RXNORM)["minConceptGroup"]["minConcept"]]
    found = {"rxnorm": rx, "medicines": wikidata(MEDICINES), "conditions": wikidata(CONDITIONS), "places": wikidata(PLACES) + wikidata(DISTRICTS)}
    for k, v in found.items():
        print(f"SOURCE {k}: {len(v)}")
    words = build(rx, found["medicines"], found["conditions"], found["places"])
    for kind in MUST_HAVE:
        mine = [w for w in words if w["kind"] == kind]
        print(f"LIST {kind}: {len(mine)} words, {sum('hi' in w for w in mine)} in Hindi, {sum('bn' in w for w in mine)} in Bengali, e.g. "
              + ", ".join(w["word"] for w in sorted(mine, key=lambda w: -w["known"])[:12]))
    bad = problems(words, before)
    if bad:
        sys.exit("NOT UPDATED. " + "; ".join(bad))
    old, new = ({(w["kind"], w["word"]) for w in x} for x in (before, words))
    print(f"CHANGED {len(new - old)} new, {len(old - new)} gone; e.g. new: {', '.join(w for _, w in sorted(new - old)[:15])}")
    if words != before:
        Path(args.out).write_text(json.dumps({"made": time.strftime("%Y-%m-%d", time.gmtime()), "sources": [
            "RxNorm, courtesy of the U.S. National Library of Medicine, which is not responsible for this product and does not endorse it",
            "Wikidata, CC0"], "words": words}, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
