"""Track A document-reading test: render invented documents, read them with an
engine, score them.

  python tools/ocr_eval/run.py --out results.json

Two versions of each page, always reported separately:
  clean      rendered page, better than any real scan
  simulated  the same page tilted, blurred, unevenly lit and noisy. This is a
             SIMULATION, not a photograph.

This is preliminary. It is NOT the plan's 3.3 test, which needs 20 real clinical
documents (Track B, blocked on consent). No handwriting is tested.
Needs: tesseract with eng, hin, ben; pango-view; Noto fonts; numpy; Pillow.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from score import char_errors, critical_found  # noqa: E402

FONT = {"english": "Noto Sans", "hindi": "Noto Sans Devanagari", "bengali": "Noto Sans Bengali"}
LANG = {"english": "eng", "hindi": "hin+eng", "bengali": "ben+eng"}


def render(doc, path: Path) -> None:
    subprocess.run(["pango-view", "--no-display", "--dpi=200", "--margin=40", f"--font={FONT[doc['script']]} 14",
                    "--text=" + "\n".join(doc["lines"]), "-o", str(path)], check=True, capture_output=True)


def simulate_photo(src: Path, dst: Path, seed: int) -> None:
    import numpy as np
    from PIL import Image, ImageFilter
    rng = np.random.default_rng(seed)
    im = Image.open(src).convert("RGB").convert("L")
    im = im.rotate(float(rng.uniform(1.0, 2.5)) * (1 if seed % 2 else -1), expand=True, fillcolor=255,
                   resample=Image.BICUBIC)
    im = im.filter(ImageFilter.GaussianBlur(1.2))
    a = np.asarray(im, dtype=float)
    light = np.linspace(0.62, 1.0, a.shape[1])[None, :]
    a = a * light + rng.normal(0, 9, a.shape)
    Image.fromarray(np.clip(a, 0, 255).astype("uint8")).save(dst, quality=60)


def tesseract(image: Path, script: str) -> str:
    return subprocess.run(["tesseract", str(image), "-", "-l", LANG[script], "--psm", "6"],
                          check=True, capture_output=True, text=True, encoding="utf-8").stdout


ENGINES = {"tesseract": tesseract}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="tesseract", choices=sorted(ENGINES))
    ap.add_argument("--out", default="results.json")
    args = ap.parse_args()
    docs = json.loads((HERE / "documents.json").read_text(encoding="utf-8"))["documents"]
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        for n, doc in enumerate(docs):
            clean, photo = Path(tmp) / f"{doc['id']}.png", Path(tmp) / f"{doc['id']}.jpg"
            render(doc, clean)
            simulate_photo(clean, photo, seed=n)
            for version, image in (("clean", clean), ("simulated", photo)):
                read = ENGINES[args.engine](image, doc["script"])
                err, chars = char_errors("\n".join(doc["lines"]), read)
                ok, want = critical_found(doc["critical"], doc["lines"], read)
                rows.append({"id": doc["id"], "script": doc["script"], "version": version, "errors": err,
                             "chars": chars, "critical_ok": ok, "critical": want, "read": read})
    Path(args.out).write_text(json.dumps({"engine": args.engine, "rows": rows}, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    print(f"ENGINE {args.engine}")
    for script in FONT:
        for version in ("clean", "simulated"):
            r = [x for x in rows if x["script"] == script and x["version"] == version]
            e, c = sum(x["errors"] for x in r), sum(x["chars"] for x in r)
            ok, w = sum(x["critical_ok"] for x in r), sum(x["critical"] for x in r)
            print(f"RESULT {script:8} {version:9} docs={len(r)} char_error={100 * e / c:.1f}% "
                  f"drug_names_and_numbers={ok}/{w}")
    for x in rows:
        print(f"DOC {x['id']:16} {x['version']:9} char_error={100 * x['errors'] / x['chars']:.1f}% {x['critical_ok']}/{x['critical']}")
    for x in rows:
        if x["critical_ok"] < x["critical"]:
            print(f"MISSED {x['id']} {x['version']} {x['critical_ok']}/{x['critical']} read={' / '.join(x['read'].split(chr(10)))[:300]}")


if __name__ == "__main__":
    main()
