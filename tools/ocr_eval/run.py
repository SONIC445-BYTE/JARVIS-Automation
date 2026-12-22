"""Track A document-reading test: render invented documents, read them with an
engine, score them.

  python tools/ocr_eval/run.py --engine tesseract|paddle|easyocr --out results.json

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
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from score import char_errors, critical_found, same_digits  # noqa: E402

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


def as_lines(pieces) -> str:
    """Pieces of text with their boxes -> lines, top to bottom, left to right.
    pieces: [(x0, y0, x1, y1, text)]. Two pieces share a line when the middle
    of one lies inside the height of the other."""
    lines = []
    for p in sorted(pieces, key=lambda p: (p[1] + p[3]) / 2):
        mid = (p[1] + p[3]) / 2
        for line in lines:
            q = line[0]
            if q[1] <= mid <= q[3] or p[1] <= (q[1] + q[3]) / 2 <= p[3]:
                line.append(p)
                break
        else:
            lines.append([p])
    return "\n".join(" ".join(p[4] for p in sorted(line)) for line in lines)


_loaded = {}


def paddle(image: Path, script: str):
    """PP-OCRv5 mobile, the plan's choice for ordinary PCs. No Bengali model."""
    if script not in ("english", "hindi"):
        return None
    if script not in _loaded:
        from paddleocr import PaddleOCR
        _loaded[script] = PaddleOCR(
            text_detection_model_name="PP-OCRv5_mobile_det",
            text_recognition_model_name={"english": "en_PP-OCRv5_mobile_rec",
                                         "hindi": "devanagari_PP-OCRv5_mobile_rec"}[script],
            use_doc_orientation_classify=False, use_doc_unwarping=False, use_textline_orientation=False,
            enable_mkldnn=False)
    r = _loaded[script].predict(str(image))[0]
    return as_lines([(*map(float, b), t) for b, t in zip(r["rec_boxes"], r["rec_texts"])])


def easyocr(image: Path, script: str):
    if script not in _loaded:
        import easyocr as lib
        _loaded[script] = lib.Reader({"english": ["en"], "hindi": ["hi", "en"], "bengali": ["bn", "en"]}[script],
                                     gpu=False, verbose=False)
    out = []
    for box, text, _sure in _loaded[script].readtext(str(image)):
        xs, ys = [float(p[0]) for p in box], [float(p[1]) for p in box]
        out.append((min(xs), min(ys), max(xs), max(ys), text))
    return as_lines(out)


def straighten(image: Path):
    """The page with the shadow taken out and the tilt undone. Tesseract lost
    whole lines on photos because of those two, not because of the letters."""
    import cv2
    import numpy as np
    grey = cv2.imread(str(image), cv2.IMREAD_GRAYSCALE)
    paper = cv2.GaussianBlur(cv2.dilate(grey, np.ones((15, 15), np.uint8)), (0, 0), 25)
    flat = cv2.divide(grey, paper, scale=255)
    small = cv2.resize(flat, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    ink = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)[1]

    def turned(im, degrees, fill, how):
        h, w = im.shape
        return cv2.warpAffine(im, cv2.getRotationMatrix2D((w / 2, h / 2), degrees, 1), (w, h), flags=how, borderValue=fill)

    def sharpness(degrees):  # straight lines of text make the row totals jump
        rows = turned(ink, degrees, 0, cv2.INTER_NEAREST).sum(axis=1, dtype=np.float64)
        return float(((rows[1:] - rows[:-1]) ** 2).sum())
    tilt = max(np.arange(-5, 5.01, 0.5), key=sharpness)
    tilt = max(np.arange(tilt - 0.5, tilt + 0.51, 0.1), key=sharpness)
    return cv2.GaussianBlur(turned(flat, float(tilt), 255, cv2.INTER_CUBIC), (0, 0), 0.8), float(tilt)


def straight(image: Path, script: str) -> str:
    import cv2
    page, _tilt = straighten(image)
    with tempfile.NamedTemporaryFile(suffix=".png") as f:
        cv2.imwrite(f.name, page)
        return tesseract(Path(f.name), script)


ENGINES = {"tesseract": tesseract, "paddle": paddle, "easyocr": easyocr, "straight": straight}


def numbers(text: str) -> list:
    """Every number on the page, as ordinary digits."""
    return re.findall(r"\d+(?:[.,:/]\d+)*", same_digits(text))


def _same_line(line: str, others: list) -> str:
    """The line in `others` that is this line, or "" if none is alike. Numbers
    are left out of the likeness: they are what is being checked."""
    from difflib import SequenceMatcher
    bare = [re.sub(r"\d", "", same_digits(t)) for t in (line, *others)]
    score, best = max(((SequenceMatcher(None, bare[0], t).ratio(), i) for i, t in enumerate(bare[1:])), default=(0, -1))
    return others[best] if score >= 0.5 else ""


def compare(doc, first: str, second: str) -> dict:
    """Two readers on one page. A number is believed only when both saw it ON THE
    SAME LINE: 75 mg and 500 mg swapped between two drugs is the worst mistake
    there is (review D3). `wrong`: believed, but not on that line of the page.
    `unseen`: on the page, and neither reader saw it, so nobody would know."""
    from collections import Counter
    truth, a, b = ([t for t in text if t.strip()] for text in (doc["lines"], first.split("\n"), second.split("\n")))
    count = lambda line: Counter(numbers(line))  # noqa: E731
    out = Counter(real=sum(len(numbers(t)) for t in truth), believed=0, wrong=0, unseen=0)
    for line in a:
        both, real = count(line) & count(_same_line(line, b)), count(_same_line(line, truth))
        out["believed"] += sum((both & real).values())
        out["wrong"] += sum((both - real).values())
    for line in truth:
        out["unseen"] += sum((count(line) - (count(_same_line(line, a)) | count(_same_line(line, b)))).values())
    out["to_check"] = out["real"] - out["believed"] - out["unseen"]
    return dict(out)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default="tesseract", choices=sorted(ENGINES))
    ap.add_argument("--second", choices=sorted(ENGINES), help="a second reader; count the numbers both agree on")
    ap.add_argument("--out", default="results.json")
    args = ap.parse_args()
    docs = json.loads((HERE / "documents.json").read_text(encoding="utf-8"))["documents"]
    rows, warm = [], set()
    with tempfile.TemporaryDirectory() as tmp:
        for n, doc in enumerate(docs):
            clean, photo = Path(tmp) / f"{doc['id']}.png", Path(tmp) / f"{doc['id']}.jpg"
            render(doc, clean)
            simulate_photo(clean, photo, seed=n)
            for version, image in (("clean", clean), ("simulated", photo)):
                if doc["script"] not in warm:  # loading the model is not reading time
                    ENGINES[args.engine](image, doc["script"])
                    warm.add(doc["script"])
                start = time.perf_counter()
                read = ENGINES[args.engine](image, doc["script"])
                seconds = time.perf_counter() - start
                if read is None:
                    continue  # this engine has no model for this script
                err, chars = char_errors("\n".join(doc["lines"]), read)
                ok, want = critical_found(doc["critical"], doc["lines"], read)
                value_ok, _ = critical_found([[i, same_digits(v)] for i, v in doc["critical"]],
                                             [same_digits(l) for l in doc["lines"]], same_digits(read))
                rows.append({"value_ok": value_ok, "id": doc["id"], "script": doc["script"], "version": version, "errors": err,
                             "chars": chars, "critical_ok": ok, "critical": want, "seconds": round(seconds, 2),
                             "read": read})
                if args.second:
                    other = ENGINES[args.second](image, doc["script"])
                    if other is not None:
                        rows[-1]["pair"] = compare(doc, read, other)
    Path(args.out).write_text(json.dumps({"engine": args.engine, "rows": rows}, ensure_ascii=False, indent=1),
                              encoding="utf-8")
    print(f"ENGINE {args.engine}")
    for script in FONT:
        for version in ("clean", "simulated"):
            r = [x for x in rows if x["script"] == script and x["version"] == version]
            if not r:
                print(f"RESULT {script:8} {version:9} no model")
                continue
            e, c = sum(x["errors"] for x in r), sum(x["chars"] for x in r)
            ok, w = sum(x["critical_ok"] for x in r), sum(x["critical"] for x in r)
            print(f"RESULT {script:8} {version:9} docs={len(r)} char_error={100 * e / c:.1f}% "
                  f"drug_names_and_numbers={ok}/{w} right_value={sum(x['value_ok'] for x in r)}/{w} seconds_per_page={sum(x['seconds'] for x in r) / len(r):.1f}")
    for script in FONT:
        for version in ("clean", "simulated"):
            r = [x["pair"] for x in rows if x["script"] == script and x["version"] == version and "pair" in x]
            if r:
                t = {k: sum(p[k] for p in r) for k in r[0]}
                print(f"PAIR {args.engine}+{args.second} {script:8} {version:9} numbers={t['real']} both_right={t['believed']} "
                      f"both_wrong={t['wrong']} person_must_check={t['to_check']} nobody_saw={t['unseen']}")
    for x in rows:
        print(f"DOC {x['id']:16} {x['version']:9} char_error={100 * x['errors'] / x['chars']:.1f}% {x['critical_ok']}/{x['critical']}")
    for x in rows:
        if x["value_ok"] < x["critical"]:
            print(f"WRONG {x['id']} {x['version']} {x['value_ok']}/{x['critical']} read={' / '.join(x['read'].split(chr(10)))}")


if __name__ == "__main__":
    main()
