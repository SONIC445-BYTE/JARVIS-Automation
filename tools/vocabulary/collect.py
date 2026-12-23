"""Builds JARVIS's list of medical words and local names from public sources.

  python tools/vocabulary/collect.py --previous old.json --out medical_words.json

Runs on GitHub once a week, never on a hospital PC. The list is SPELLINGS ONLY:
no dose, no use, no warning. JARVIS may use it to ask "did you say ceftriaxone?"
and for nothing else.

Sources
  RxNorm (US National Library of Medicine, prescribable set): ingredient names.
  Jan Aushadhi, the government's own medicine list (Press Information Bureau).
  Wikidata (CC0): international and Indian names, Hindi and Bengali spellings,
  conditions, places in every state of India. Anyone can edit Wikidata, so a medicine from
  there needs an ATC code and one more sign: RxNorm, a WHO name, or many languages.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent))
from AgentCore import vocabulary  # noqa: E402
from AgentCore.vocabulary import NEVER  # noqa: E402

AGENT = "JARVIS-Automation vocabulary builder (https://github.com/SONIC445-BYTE/JARVIS-Automation)"
RXNORM = "https://rxnav.nlm.nih.gov/REST/Prescribe/allconcepts.json?tty=IN"
WIKIDATA = "https://query.wikidata.org/sparql"
#: First only the item numbers, then their names a few hundred at a time:
#: Wikidata stops any question that takes over a minute.
ITEMS = {
    "medicines": ["SELECT DISTINCT ?item WHERE { ?item wdt:P267 ?atc }"],
    "conditions": ["SELECT DISTINCT ?item WHERE { ?item wdt:P494|wdt:P4229 ?icd ; wikibase:sitelinks ?n . FILTER(?n >= 8) }"],
}
STATES = "SELECT DISTINCT ?item WHERE { VALUES ?kind { wd:Q12443800 wd:Q467745 } ?item wdt:P31 ?kind . FILTER NOT EXISTS { ?item wdt:P576 ?ended } }"
#: One to four steps below a state (division, district, subdivision, town). A place
#: needs pages in this many languages; the home state is searched more finely.
BELOW = "SELECT DISTINCT ?item WHERE { ?item wdt:P131%s wd:%s ; wikibase:sitelinks ?n . FILTER(?n >= %d) }"
STEPS = ("", "/wdt:P131", "/wdt:P131/wdt:P131", "/wdt:P131/wdt:P131/wdt:P131")
HOME, FINE, COARSE = "Q1356", 3, 6
#: The 2,110 medicines of the government's Jan Aushadhi shops (Press Information Bureau, list to 31 Dec 2025).
JAN_AUSHADHI = "https://static.pib.gov.in/WriteReadData/specificdocs/documents/2026/feb/doc202626781701.pdf"
WHO_NAMES = """SELECT DISTINCT ?item ?inn WHERE { ?item wdt:P2275 ?inn . FILTER(LANG(?inn) = "en") }"""
NAMES = """SELECT ?item ?name ?known (LANG(?name) AS ?lang) WHERE { VALUES ?item { %s } ?item rdfs:label ?name ; wikibase:sitelinks ?known .
  FILTER(LANG(?name) IN ("en", "hi", "bn")) }"""
OTHER_NAMES = """SELECT ?item ?name WHERE { VALUES ?item { %s } ?item skos:altLabel ?name . FILTER(LANG(?name) = "en") }"""
KINDS = """SELECT DISTINCT ?item ?what WHERE { VALUES ?item { %s } ?item wdt:P31/rdfs:label ?what . FILTER(LANG(?what) = "en") }"""
#: Gliclazide isn't sold in America and Wikidata lacks its WHO name. An ATC code
#: and pages in this many languages also count: that many people would see a prank.
WELL_KNOWN = 10
#: A word only the Jan Aushadhi list has must at least sound like a medicine.
MEDICINE_ENDINGS = ("ine", "ol", "one", "ide", "ate", "cin", "llin", "pam", "lam", "pril", "tan", "zole", "xime", "xone", "vir", "nib", "mab",
                    "tin", "ium", "fen", "cam", "din", "zin", "pin", "lin", "sin", "ase", "ene", "ane", "oxin", "amil", "trel", "tril", "stat")
#: On the lists, but too ordinary to ask about.
EVERYDAY = {"water", "honey", "charcoal", "salt", "sugar", "oil", "air", "war", "vaccine", "amino acid", "protein", "starch", "lactose", "pectin"}
A_PLACE = re.compile(r"district|subdivision|community development block|\bcity|town|municipality|village|settlement|metropolis|megacity", re.I)

#: One word or a short name in plain letters. Nothing else gets in.
PLAIN = re.compile(r"[A-Za-z][A-Za-z'\-]{2,29}(?: [A-Za-z][A-Za-z'\-]{1,29}){0,2}")
OWN_SCRIPT = {"hi": re.compile(r"[\u0900-\u097f\u200c\u200d .\-]{2,60}"), "bn": re.compile(r"[\u0980-\u09ff\u0964\u200c\u200d .\-]{2,60}")}
#: If one of these is missing, a source broke. Better last week's list than this one.
MUST_HAVE = {"medicine": ["paracetamol", "acetaminophen", "ceftriaxone", "metformin", "salbutamol", "furosemide", "amoxicillin", "gliclazide"],
             "condition": ["pneumonia", "tuberculosis", "malaria"], "place": ["jhargram", "bankura", "kharagpur", "asansol", "kochi", "guwahati", "leh", "nashik", "coimbatore"]}


def get(url: str, form: dict | None = None, tries: int = 4) -> dict:
    for n in range(tries):
        try:
            ask = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/json"},
                                         data=urllib.parse.urlencode(form).encode() if form else None)
            with urllib.request.urlopen(ask, timeout=120) as r:
                return json.load(r)
        except Exception as e:
            if n == tries - 1:
                raise
            print(f"retry after {type(e).__name__} {getattr(e, 'code', '')} from {url[:40]}", file=sys.stderr, flush=True)
            time.sleep(20 * (n + 1))
    raise AssertionError


def ask(query: str) -> list[dict]:
    rows = get(WIKIDATA, {"query": query, "format": "json"})["results"]["bindings"]
    time.sleep(1)
    return [{k: v["value"].rsplit("/entity/", 1)[-1] for k, v in r.items()} for r in rows]


def batches(query: str, items: list[str], size: int = 300):
    for i in range(0, len(items), size):
        yield from ask(query % " ".join(f"wd:{x}" for x in items[i:i + size]))


def wikidata(name: str) -> list[dict]:
    if name == "places":
        states = sorted({r["item"] for r in ask(STATES)} | {HOME})
        print(f"STATES: {len(states)}", flush=True)
        inside = {s: s for s in states}
        for state in states:
            for step in STEPS:
                inside.update({r["item"]: state for r in ask(BELOW % (step, state, FINE if state == HOME else COARSE)) if r["item"] not in states})
        items = sorted(inside)
        print(f"INSIDE INDIA: {len(items)}", flush=True)
        items = sorted(set(states) | {r["item"] for r in batches(KINDS, items) if A_PLACE.search(r["what"])})
    else:
        items = sorted({r["item"] for q in ITEMS[name] for r in ask(q)})
    found: dict[str, dict] = {}
    for r in batches(NAMES, items):
        row = found.setdefault(r["item"], {"item": r["item"], "known": r["known"]})
        row[r["lang"]] = r["name"]
    print(f"WIKIDATA {name}: {len(items)} items, {sum('en' in r for r in found.values())} with an English name", flush=True)
    rows = [r for r in found.values() if "en" in r]
    for r in rows if name == "places" else []:
        r["state"] = found.get(inside[r["item"]], {}).get("en", "")
    return rows


#: Not medicines: forms, units and packing words in the Jan Aushadhi list.
_NOT_A_NAME = set("""acid adult advanced alcohol based bottle calcium capsule capsules chewable cleanser combipack concentrate controlled coated cream
delayed dental device dispersible diaper disposable dressing drops dry dusting dose each elastic effervescent enteric extended external extract eye film
foam free gastro gauze gel glove gloves granules hand hard human infusion inhalation inhaler injection intravenous kit large liquid lotion lozenges
machine mask medium modified monitor mouth nasal nebuliser needle ointment ophthalmic oral pack paediatric pads paste pediatric pessaries plus
powder pregnancy prefilled prolonged protein release resistant respules respirator rotacaps sachet sanitary sanitizer sanitiser shampoo size small soap
soft sodium solution spray sterile strips suppositories surgical suspension sustained syringe syrup system tablet tablets test topical transdermal
tube unit units vaginal vial vitamin vitamins wash water with without women powder potassium magnesium zinc iron hydrochloride phosphate sulphate
sulfate maleate tartrate besylate acetate citrate fumarate succinate mesylate bromide chloride nitrate gluconate""".split())


def jan_aushadhi() -> list[str]:
    """Words from the government's list that look like a medicine's name."""
    import io
    from pypdf import PdfReader
    with urllib.request.urlopen(urllib.request.Request(JAN_AUSHADHI, headers={"User-Agent": AGENT}), timeout=120) as r:
        pages = PdfReader(io.BytesIO(r.read())).pages
    text = "\n".join(page.extract_text() for page in pages)
    found = {w.lower() for w in re.findall(r"\b[A-Z][A-Za-z]{5,24}\b", text)}
    return sorted(w for w in found if w not in _NOT_A_NAME)


def clean(name: str) -> str:
    name = " ".join(name.split())
    return name if PLAIN.fullmatch(name) else ""


def build(rxnorm: list[str], indian: list[str], medicines: list[dict], who_names: dict[str, str], other_names: list[dict], conditions: list[dict], everyday_names: list[dict],
          places: list[dict], by_hand: dict[str, str]) -> list[dict]:
    words: dict[tuple[str, str], dict] = {}

    def add(kind: str, name: str, row: dict | None = None):
        name = clean(name)
        if not name or name.lower() in EVERYDAY or NEVER.search(name):
            return
        name = name if kind == "place" else name.lower()
        w = words.setdefault((kind, name.lower()), {"word": name, "kind": kind, "known": 0})
        row = row or {}
        w["known"] = max(w["known"], int(row.get("known", 0)))
        if clean(row.get("state", "").replace("&", "and")):
            w["state"] = row["state"]
        for lang, plain in OWN_SCRIPT.items():
            if plain.fullmatch(row.get(lang, "")):
                w[lang] = row[lang]
    official = {clean(n).lower() for n in rxnorm} - {""}
    for r in medicines:
        who = who_names.get(r["item"], "")
        for name in {r["en"], who}:
            if clean(name).lower() in official or who or int(r["known"]) >= WELL_KNOWN:
                add("medicine", name, r)
    known = {r["item"]: r for r in medicines}
    for r in other_names:  # acetaminophen for paracetamol: a second name counts only if RxNorm has it
        if clean(r["name"]).lower() in official and " " not in r["name"]:
            add("medicine", r["name"], {"known": known[r["item"]]["known"]})
    for name in indian:
        if (("medicine", name) in words) or name in official or name.endswith(MEDICINE_ENDINGS):
            add("medicine", name)
    # RxNorm alone is not enough: it also lists zein, mica and bran, and those
    # were "heard" in ordinary sentences (hearing test 51178201658).
    for r in conditions:
        add("condition", r["en"], r)
    known = {r["item"]: r for r in conditions}
    for r in everyday_names:  # dengue for dengue fever, cirrhosis for liver cirrhosis
        if " " not in r["name"] and "-" not in r["name"].removeprefix("pre-") and len(r["name"]) >= 6:
            add("condition", r["name"], {"known": known[r["item"]]["known"]})
    for word, kind in by_hand.items():
        add(kind, word, {"known": 40})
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
    ap.add_argument("--rules-changed", action="store_true", help="a person changed this script, so a big change is expected")
    args = ap.parse_args()
    before = json.loads(Path(args.previous).read_text(encoding="utf-8"))["words"] if args.previous and Path(args.previous).exists() else []
    rx = [c["name"] for c in get(RXNORM)["minConceptGroup"]["minConcept"]]
    print(f"RXNORM: {len(rx)} ingredients", flush=True)
    who = {r["item"]: r["inn"] for r in ask(WHO_NAMES)}
    print(f"WHO NAMES: {len(who)}", flush=True)
    indian = jan_aushadhi()
    print(f"JAN AUSHADHI: {len(indian)} words", flush=True)
    medicines = wikidata("medicines")
    others = list(batches(OTHER_NAMES, [r["item"] for r in medicines]))
    conditions = wikidata("conditions")
    common = [r["item"] for r in conditions if int(r["known"]) >= 40]
    words = build(rx, indian, medicines, who, others, conditions, list(batches(OTHER_NAMES, common)), wikidata("places"), vocabulary._lines(vocabulary.BUILT_IN / "local_words.txt"))
    already = {w["word"].lower() for w in words}
    print("JAN AUSHADHI words left out: " + ", ".join(w for w in indian if w not in already)[:3000])
    for kind in MUST_HAVE:
        mine = [w for w in words if w["kind"] == kind]
        print(f"LIST {kind}: {len(mine)} words, {sum('hi' in w for w in mine)} in Hindi, {sum('bn' in w for w in mine)} in Bengali, e.g. "
              + ", ".join(w["word"] for w in sorted(mine, key=lambda w: -w["known"])[:12]))
    bad = problems(words, [] if args.rules_changed else before)
    if bad:
        sys.exit("NOT UPDATED. " + "; ".join(bad))
    # What a computer voice sounded like saying each name (sounds_like.py) stays with it.
    sounds = {w["word"].lower(): w["as"] for w in before if "as" in w}
    for w in words:
        if w["word"].lower() in sounds:
            w["as"] = sounds[w["word"].lower()]
    old, new = ({(w["kind"], w["word"]) for w in x} for x in (before, words))
    print(f"CHANGED {len(new - old)} new, {len(old - new)} gone; e.g. new: {', '.join(w for _, w in sorted(new - old)[:15])}")
    if words != before:
        text = (json.dumps({"made": time.strftime("%Y-%m-%d", time.gmtime()), "sources": [
            "RxNorm, courtesy of the U.S. National Library of Medicine, which is not responsible for this product and does not endorse it",
            "Jan Aushadhi (PMBJP) medicine list, Press Information Bureau, Government of India", "Wikidata, CC0"], "words": words}, ensure_ascii=False, indent=0) + "\n").encode()
        out = Path(args.out)
        out.write_bytes(text)
        out.with_name("latest.json").write_text(json.dumps({"made": json.loads(text)["made"], "file": out.name, "bytes": len(text),
                                                            "sha256": hashlib.sha256(text).hexdigest()}) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
