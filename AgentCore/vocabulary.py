"""JARVIS's own list of medicines, conditions, tests and local places.

It lives on this PC and works without the internet. The list on GitHub renews
itself every week. JARVIS connects to it only with permission (AgentCore/permissions.py):
by default it asks when its own list is old, and looks after a yes. A newer list is
used if it passes the checks here. The request is always the same address and
carries nothing about anyone.

The list holds SPELLINGS ONLY: no dose, no use, no warning. It exists so that
JARVIS can ask "did you say ceftriaxone?". It never changes a word by itself.

Kept in ~/.jarvis/words (or JARVIS_WORDS_DIR):
  medical_words.json   the newest list that passed the checks
  previous.json        the one before it, used if the newest is damaged
  my_words.txt         your own words, one per line; never touched by an update
Set JARVIS_WORDS_UPDATE=0 to never look online, whatever was said.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ADDRESS = "https://raw.githubusercontent.com/SONIC445-BYTE/JARVIS-Automation/vocabulary/"
BUILT_IN = Path(__file__).resolve().parent / "data"
DAY = 24 * 3600
EVERY = 7 * DAY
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


def switched_off() -> bool:
    return os.environ.get("JARVIS_WORDS_UPDATE", "1").strip() == "0"


def _allowed() -> str:
    """"ask", "auto" or "off"."""
    from AgentCore import permissions
    return "off" if switched_off() else permissions.get("words")


def _since(name: str, now: float) -> float:
    """Seconds since this was noted; very long if never, or if the clock went back."""
    try:
        gone = now - float((folder() / name).read_text())
    except (OSError, ValueError):
        return float("inf")
    return gone if gone >= 0 else float("inf")


def _note(name: str, now: float) -> None:
    folder().mkdir(parents=True, exist_ok=True)
    (folder() / name).write_text(str(now))


def look(now: Optional[float] = None) -> Tuple[str, str]:
    """Connect and take a newer list if there is one. Only call this with permission.
    ("new" | "same" | "damaged" | "failed", what happened). Any trouble leaves the
    present list in use."""
    now = now if now is not None else time.time()
    home = folder()
    try:
        latest = json.loads(_fetch("latest.json", 2000))
        have = current()["made"]
        if not isinstance(latest.get("made"), str) or latest["made"] <= have:
            result = "same", f"already the newest ({have})"
        else:
            raw = _fetch("medical_words.json", _MAX_BYTES)
            new = check(raw) if hashlib.sha256(raw).hexdigest() == latest.get("sha256") else None
            if new is None or new["made"] != latest["made"]:
                return "damaged", "the new list is damaged, so I kept the old one"
            home.mkdir(parents=True, exist_ok=True)
            old = home / "medical_words.json"
            if _read(old):
                os.replace(old, home / "previous.json")
            _put(old, raw)
            result = "new", f"new list from {new['made']}: {len(new['words'])} words"
        _note("last_look.txt", now)
        return result
    except Exception as e:  # no internet, GitHub down, disk full
        return "failed", f"couldn't look ({type(e).__name__}), so I kept the present list"


def refresh(now: Optional[float] = None) -> str:
    """The weekly look, for someone who allowed it once and for all ("auto")."""
    now = now if now is not None else time.time()
    if _allowed() != "auto":
        return "off"
    return "looked this week" if _since("last_look.txt", now) < EVERY else look(now)[1]


def refresh_in_background() -> Optional[threading.Thread]:
    """At the start. Without the standing permission nothing connects."""
    if _allowed() != "auto":
        return None
    t = threading.Thread(target=lambda: print(f"[Words] {refresh()}"), name="jarvis-words", daemon=True)
    t.start()
    return t


def _made_at() -> float:
    """When the list on this PC was made. A list from yesterday isn't old, even if
    nobody ever looked for a newer one."""
    try:
        return datetime.fromisoformat(current()["made"]).timestamp()
    except (ValueError, OverflowError, OSError):
        return 0.0


def should_ask(needed: bool = False, now: Optional[float] = None) -> bool:
    """Is it time for the question? Once a week; the next day if a name was missing
    ("needed"). Never twice in a day, and not again for a week after a no."""
    now = now if now is not None else time.time()
    if _allowed() != "ask":
        return False
    made = _made_at()
    return (min(_since("last_look.txt", now), now - made if now >= made else float("inf")) >= (DAY if needed else EVERY)
            and _since("last_no.txt", now) >= EVERY and _since("last_asked.txt", now) >= DAY)


def asked(refused: bool, now: Optional[float] = None) -> None:
    now = now if now is not None else time.time()
    try:
        _note("last_asked.txt", now)
        if refused:
            _note("last_no.txt", now)
    except OSError as e:
        print(f"[Words] couldn't note that I asked: {type(e).__name__}")


def _day(made: str) -> str:
    try:
        d = datetime.fromisoformat(made)
        return f"{d.day} {d:%B %Y}"
    except ValueError:
        return "an unknown day"


def age() -> str:
    """One sentence about the list on this PC."""
    have = current()
    return f"My list of medicines and places is from {_day(have['made'])} and has {len(have['words'])} words."


QUESTION = "May I connect to GitHub and get the newest one? Nothing about you or a patient is sent. Say yes or no."
_WAIT = 60


def look_now() -> Tuple[bool, str]:
    """After a yes, or on an order. (did it work, what to say)"""
    got: List[Tuple[str, str]] = []
    t = threading.Thread(target=lambda: got.append(look()), name="jarvis-words", daemon=True)
    t.start()
    t.join(_WAIT)
    if not got:
        return True, "It's taking long. I'll go on trying in the background and use the new list from my next start if it arrives."
    how, what = got[0]
    print(f"[Words] {what}")
    if how == "new":
        return True, f"I have the new list of medicines and places: {len(current()['words'])} words, from {_day(current()['made'])}. I'll use it from my next start."
    if how == "same":
        return True, f"I already have the newest list of medicines and places, from {_day(current()['made'])}."
    if how == "damaged":
        return False, "The new list arrived damaged, so I kept the one I have."
    return False, "I couldn't reach GitHub, so I kept the list I have."
