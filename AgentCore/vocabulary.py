"""JARVIS's own list of medicines, conditions, tests and local places.

It lives on this PC and works without the internet. Once a week JARVIS looks for
a newer list and, if it passes the checks here, uses it from then on. The request
is always the same address and carries nothing about anyone.

The list holds SPELLINGS ONLY: no dose, no use, no warning. It exists so that
JARVIS can ask "did you say ceftriaxone?". It never changes a word by itself.

Kept in ~/.jarvis/words (or JARVIS_WORDS_DIR):
  medical_words.json   the newest list that passed the checks
  previous.json        the one before it, used if the newest is damaged
  my_words.txt         your own words, one per line; never touched by an update
Set JARVIS_WORDS_UPDATE=0 to never look online.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from pathlib import Path
from typing import Dict, List, Optional

ADDRESS = "https://raw.githubusercontent.com/SONIC445-BYTE/JARVIS-Automation/vocabulary/"
BUILT_IN = Path(__file__).resolve().parent / "data"
EVERY = 7 * 24 * 3600
_MAX_BYTES = 5_000_000
_KINDS = {"medicine", "condition", "place", "test", "finding", "scheme"}
_HEARD_AS = re.compile(r"[a-z'][a-z' -]{2,59}")  # the model's own words: "fill-in", "'em"
_PLAIN = re.compile(r"[A-Za-z][A-Za-z0-9'\- ]{1,79}")
#: Never on the list and never asked, because JARVIS reads its guesses aloud: "did you say ...?"
NEVER = re.compile(r"suicid|kill|murder|self-?(?:harm|inflict|mutil|injur|death)|abus|rape|incest|violen|assault|pedophil|paedophil|perver|wuhan|chinese|"
                   r"mongol|retard|idiot|imbecil|cretin|moron|cripple|insan|lunatic|madness|homosex|transsex|transvest|bastard|whore|slut|numbskull|dimwit|"
                   r"dullard|dimbulb|behead|decapitat|execution|nympho|frigid|impoten|hanging|strangl|torture|massacre|terroris|warfare|cannibal|necrophil|"
                   r"zoophil|bestial|fetish|sadis|masochis|exhibitionis|voyeur|prostitut|hooker|fatness|drunken|senility|hostility|malinger", re.I)
_MUST_HAVE = ("paracetamol", "ceftriaxone", "metformin", "tuberculosis", "jhargram")


def folder() -> Path:
    return Path(os.environ.get("JARVIS_WORDS_DIR") or Path.home() / ".jarvis" / "words")


def check(raw: bytes) -> Optional[dict]:
    """The list, or None if it isn't one we would use."""
    try:
        data = json.loads(raw)
        words = data["words"]
        good = (isinstance(data["made"], str) and re.fullmatch(r"\d{4}-\d\d-\d\d(?:T\d\d:\d\d)?", data["made"]) and 1000 <= len(words) <= 50_000
                and all(w["kind"] in _KINDS and _PLAIN.fullmatch(w["word"]) and type(w.get("known", 0)) is int
                        and isinstance(w.get("state", ""), str) for w in words)
                and all(len(w["as"]) <= 4 and all(_HEARD_AS.fullmatch(t) for t in w["as"]) for w in words if "as" in w))
    except (ValueError, KeyError, TypeError, AttributeError):
        return None
    if not good:
        return None
    have = {w["word"].lower() for w in words}
    return data if all(m in have for m in _MUST_HAVE) else None


def _read(path: Path) -> Optional[dict]:
    try:
        return check(path.read_bytes())
    except OSError:
        return None


def current() -> dict:
    """The newest usable list on this PC. The one shipped with JARVIS is always there."""
    lists = [_read(p) for p in (folder() / "medical_words.json", folder() / "previous.json", BUILT_IN / "medical_words.json")]
    return max((x for x in lists if x), key=lambda x: x["made"], default={"made": "", "words": []})


def _lines(path: Path) -> Dict[str, str]:
    kind, out = "place", {}
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return out
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if re.fullmatch(r"\[\w+\]", line):
            kind = line[1:-1].lower()
        elif _PLAIN.fullmatch(line):
            out[line.lower()] = kind
    return out


def words() -> Dict[str, str]:
    """{spelling in small letters: kind}. Your own words win."""
    out = {w["word"].lower(): w["kind"] for w in current()["words"]}
    out.update(_lines(BUILT_IN / "local_words.txt"))
    out.update(_lines(folder() / "my_words.txt"))
    return {w: kind for w, kind in out.items() if not NEVER.search(w)}


#: A place in another state is listened for only if it is this well known (pages
#: in this many languages). With all 8,000 places, one ordinary sentence in three
#: "had" a town in it (hearing test 51228482635).
WELL_KNOWN_PLACE = 35
#: Conditions are listened for only if they look like medicine and are not rare.
#: Everyday ones ("bleeding", "freezing") the first ear hears by itself, and in the
#: second they only caused needless questions. Others: data/local_words.txt.
WELL_KNOWN_CONDITION = 15
_MEDICAL = re.compile(r"(?:itis|osis|oma|a?emia|pathy|algia|uria|iasis|plegia|pno?ea|trophy|plasia|ectasis|rrh(?:o?ea|age)|megaly|penia|lepsy|thorax|opia|"
                      r"paresis|stenosis|toxicity|thrombosis|ptysis|lithiasis|malacia|cytosis|o?edema|thyroidism|effusion|embolism|infarction|"
                      r"failure|syndrome|dystrophy|palsy)$")


#: What people call some states, and what the list calls them.
_STATES = {"delhi": "national capital territory of delhi", "new delhi": "national capital territory of delhi", "nct of delhi": "national capital territory of delhi",
           "orissa": "odisha", "pondicherry": "puducherry", "uttaranchal": "uttarakhand", "jammu": "jammu and kashmir", "kashmir": "jammu and kashmir",
           "andaman": "andaman and nicobar islands", "daman": "dadra and nagar haveli and daman and diu", "bengal": "west bengal"}
#: Medicines by the book, but everyday words when spoken: the first ear hears them
#: by itself, and a question about them would only be in the way.
_EVERYDAY_THINGS = frozenset("silver chocolate dressing intimate mercury hygiene feather cosmetics aluminium helium silicone dioxide hormone collagen antidote peptide "
                             "xenon chromium polyethylene polystyrene propylene moisturizer licorice camphor paraffin borax kaolin turpentine creosote".split())


def listen_for(state: Optional[str] = None) -> Dict[str, dict]:
    """The names the second ear may hear: every medicine, condition and test, the
    places of this state, and well-known places of all India. {name: {kind, known}}
    The state is West Bengal unless JARVIS_STATE says otherwise."""
    state = (state or os.environ.get("JARVIS_STATE") or "West Bengal").strip().lower()
    state = _STATES.get(state, state)
    out = {}
    for w in current()["words"]:
        known = w.get("known", 0)
        if (w["kind"] == "medicine" or (w["kind"] == "condition" and known >= WELL_KNOWN_CONDITION and _MEDICAL.search(w["word"].lower()))
                or (w["kind"] == "place" and (known >= WELL_KNOWN_PLACE or w.get("state", "").lower() == state))):
            out[w["word"].lower()] = {"kind": w["kind"], "known": w.get("known", 0), "as": w.get("as", [])}
    for source in (BUILT_IN / "local_words.txt", folder() / "my_words.txt"):
        for word, kind in _lines(source).items():
            old = out.get(word, {})
            out[word] = {"kind": kind, "known": max(WELL_KNOWN_PLACE, old.get("known", 0)), "as": old.get("as", [])}
    return {w: about for w, about in out.items() if not NEVER.search(w) and w not in _EVERYDAY_THINGS}


def _fetch(name: str, limit: int) -> bytes:
    import requests
    with requests.get(ADDRESS + name, timeout=30, stream=True, allow_redirects=False) as r:
        if r.status_code != 200:
            raise OSError(f"answer {r.status_code}")
        body = b""
        for piece in r.iter_content(65536):
            body += piece
            if len(body) > limit:
                raise OSError("too large")
        return body


def _put(path: Path, raw: bytes) -> None:
    part = path.with_suffix(".part")
    part.write_bytes(raw)
    os.replace(part, path)  # never a half-written list


def refresh(now: Optional[float] = None) -> str:
    """Look for a newer list. Returns what happened, in plain words. Any trouble
    leaves the present list in use."""
    if os.environ.get("JARVIS_WORDS_UPDATE", "1").strip() == "0":
        return "off"
    home, now = folder(), now if now is not None else time.time()
    looked = home / "last_look.txt"
    try:
        if now - float(looked.read_text()) < EVERY:
            return "looked this week"
    except (OSError, ValueError):
        pass
    try:
        latest = json.loads(_fetch("latest.json", 2000))
        have = current()["made"]
        if not isinstance(latest.get("made"), str) or latest["made"] <= have:
            result = f"already the newest ({have})"
        else:
            raw = _fetch("medical_words.json", _MAX_BYTES)
            new = check(raw) if hashlib.sha256(raw).hexdigest() == latest.get("sha256") else None
            if new is None or new["made"] != latest["made"]:
                return "the new list is damaged, so I kept the old one"
            home.mkdir(parents=True, exist_ok=True)
            old = home / "medical_words.json"
            if _read(old):
                os.replace(old, home / "previous.json")
            _put(old, raw)
            result = f"new list from {new['made']}: {len(new['words'])} words"
        home.mkdir(parents=True, exist_ok=True)
        looked.write_text(str(now))
        return result
    except Exception as e:  # no internet, GitHub down, disk full: try again next start
        return f"couldn't look ({type(e).__name__}), so I kept the present list"


def refresh_in_background() -> threading.Thread:
    t = threading.Thread(target=lambda: print(f"[Words] {refresh()}"), name="jarvis-words", daemon=True)
    t.start()
    return t
