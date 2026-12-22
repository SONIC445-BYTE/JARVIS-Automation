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
LABELS = """?item rdfs:label ?en ; wikibase:sitelinks ?known . FILTER(LANG(?en) = "en")
  OPTIONAL { ?item rdfs:label ?hindi . FILTER(LANG(?hindi) = "hi") } OPTIONAL { ?item rdfs:label ?bengali . FILTER(LANG(?bengali) = "bn") }"""
#: Kept small on purpose: Wikidata stops any question that takes over a minute.
QUERIES = {
    "medicines": [f"""SELECT DISTINCT ?item ?en ?hindi ?bengali ?known ?atc WHERE {{ {{ SELECT ?item (SAMPLE(?a) AS ?atc) WHERE {{ ?item wdt:P267 ?a }} GROUP BY ?item }} {LABELS} }}"""],
    "who_names": ["""SELECT DISTINCT ?item ?inn WHERE { ?item wdt:P2275 ?inn . FILTER(LANG(?inn) = "en") }"""],
    "conditions": [f"""SELECT DISTINCT ?item ?en ?hindi ?bengali ?known WHERE {{ {{ SELECT DISTINCT ?item WHERE {{ ?item wdt:P494 ?i ; wikibase:sitelinks ?n . FILTER(?n >= 8) }} }} {LABELS} }}"""],
    # district, subdivision, block, city, town, municipality, census town, village; one to three steps below West Bengal
    "places": [f"""SELECT DISTINCT ?item ?en ?hindi ?bengali ?known WHERE {{ {{ SELECT DISTINCT ?item WHERE {{
  ?item wdt:P131{step} wd:Q1356 ; wikibase:sitelinks ?n . FILTER(?n >= 3) }} }} ?item wdt:P31 ?type .
  ?type rdfs:label ?what . FILTER(LANG(?what) = "en" && REGEX(?what, "district|subdivision|block|city|town|municipality|village|settlement|metropolis", "i")) {LABELS} }}"""
               for step in ("", "/wdt:P131", "/wdt:P131/wdt:P131")],
}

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
            print(f"retry after {type(e).__name__} {getattr(e, 'code', '')} from {url[:40]}", file=sys.stderr, flush=True)
            time.sleep(20 * (n + 1))
    raise AssertionError


def wikidata(name: str) -> list[dict]:
    rows = []
    for query in QUERIES[name]:
        start = time.time()
        got = get(WIKIDATA + "?" + urllib.parse.urlencode({"query": query, "format": "json"}))["results"]["bindings"]
        print(f"WIKIDATA {name}: {len(got)} rows in {time.time() - start:.0f} s", flush=True)
        rows += [{k: v["value"] for k, v in r.items()} for r in got]
        time.sleep(3)
    return rows


def clean(name: str) -> str:
    name = " ".join(name.split())
    return name if PLAIN.fullmatch(name) else ""


def build(rxnorm: list[str], medicines: list[dict], who_names: dict[str, str], conditions: list[dict], places: list[dict]) -> list[dict]:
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
        who = who_names.get(r["item"], "")
        for name in {r["en"], who}:
            if clean(name).lower() in official or (who and r.get("atc")):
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
    print(f"RXNORM: {len(rx)} ingredients", flush=True)
    who = {r["item"]: r["inn"] for r in wikidata("who_names")}
    words = build(rx, wikidata("medicines"), who, wikidata("conditions"), wikidata("places"))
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
