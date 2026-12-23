"""How well can text on the screen be read and found, when an app hides its buttons?

Runs on a real Windows desktop. The apps here do NOT hide their buttons, so
Windows itself says what each control is called and where it is: that is the
answer key. Each reader gets only a picture of the window. For every name that
exactly one control has, the reader is asked "where is this?":

  RIGHT    one place found, and it is inside that control
  WRONG    one place found, but somewhere else: a press would hit the wrong thing
  NONE     not found, or found in several places: JARVIS would not press

Names of icons without words can't be read by anyone, so "seen by any" counts
the names that at least one reader found in the right place.
"""
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
KINDS = ("Button", "MenuItem", "TabItem", "CheckBox", "RadioButton", "Hyperlink", "ListItem", "SplitButton", "TreeItem")


def plain(s):
    return " ".join(re.sub(r"[^\w]+", " ", s.lower()).split())


# Each reader: picture (numpy, RGB) -> list of (text, left, top, right, bottom), one per word or line.
def rapid():
    from rapidocr_onnxruntime import RapidOCR
    engine = RapidOCR()

    def read(img):
        out, _ = engine(img[:, :, ::-1])
        return [(t, min(p[0] for p in box), min(p[1] for p in box), max(p[0] for p in box), max(p[1] for p in box)) for box, t, _ in out or []]
    return read


def windows():
    import asyncio
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.security.cryptography import CryptographicBuffer
    engine = OcrEngine.try_create_from_language(Language("en-US")) or OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("no reading language installed")

    def read(img):
        import numpy as np
        h, w = img.shape[:2]
        bgra = np.dstack([img[:, :, ::-1], np.full((h, w), 255, np.uint8)]).tobytes()
        bmp = SoftwareBitmap.create_copy_from_buffer(CryptographicBuffer.create_from_byte_array(bgra), BitmapPixelFormat.BGRA8, w, h)

        async def go():
            return await engine.recognize_async(bmp)
        return [(x.text, x.bounding_rect.x, x.bounding_rect.y, x.bounding_rect.x + x.bounding_rect.width, x.bounding_rect.y + x.bounding_rect.height)
                for line in asyncio.run(go()).lines for x in line.words]
    return read


def tesseract():
    import pytesseract
    pytesseract.pytesseract.tesseract_cmd = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
    pytesseract.get_tesseract_version()

    def read(img):
        import cv2
        big = cv2.resize(img, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        d = pytesseract.image_to_data(big, config="--psm 11", output_type=pytesseract.Output.DICT)
        return [(t, d["left"][i] / 2, d["top"][i] / 2, (d["left"][i] + d["width"][i]) / 2, (d["top"][i] + d["height"][i]) / 2)
                for i, t in enumerate(d["text"]) if t.strip()]
    return read


def places(name, pieces):
    """Every place where exactly these words stand together, with nothing close
    beside them ("Save" is not "Save as"). A piece may hold several words: then
    the place is worked out from the letters before it."""
    words = []
    for t, l, tp, r, b in pieces:
        n = max(len(t), 1)
        for m in re.finditer(r"\w+", t):
            words.append((m.group().lower(), l + (r - l) * m.start() / n, tp, l + (r - l) * m.end() / n, b))
    want, found = plain(name).split(), []
    for i, w in enumerate(words):
        if not want or w[0] != want[0]:
            continue
        run = [w]
        for nxt in want[1:]:
            near = [x for x in words if x[0] == nxt and abs(x[2] - run[-1][2]) < (run[-1][4] - run[-1][2]) and 0 <= x[1] - run[-1][3] + 2 < 1.4 * (run[-1][4] - run[-1][2])]
            if not near:
                break
            run.append(min(near, key=lambda x: x[1]))
        if len(run) < len(want):
            continue
        high = run[0][4] - run[0][2]
        beside = [x for x in words if x not in run and abs(x[2] - run[0][2]) < high * .6
                  and (0 <= x[1] - run[-1][3] + 2 < .6 * high or 0 <= run[0][1] - x[3] + 2 < .6 * high)]
        if not beside:
            found.append((run[0][1], run[0][2], run[-1][3], run[0][4]))
    return found


def main():
    import mss
    import numpy as np
    from live_check import APPS
    from platform_adapters import any_app as ui
    readers = {}
    for make in (rapid, windows, tesseract):
        try:
            readers[make.__name__] = make()
        except Exception as e:
            print(f"READER {make.__name__} not available: {type(e).__name__}: {e}")
    total = {r: {"RIGHT": 0, "WRONG": 0, "NONE": 0, "time": []} for r in readers}
    seen_any = names_all = 0
    for name, start, _ in APPS:
        try:
            subprocess.Popen(start)
        except Exception as e:
            print(f"APP {name}: not here ({type(e).__name__})")
            continue
        window = None
        for _ in range(20):
            time.sleep(1)
            window, _p = ui.find_window(name)
            if window is not None:
                break
        if window is None:
            print(f"APP {name}: no window")
            continue
        time.sleep(3)
        try:
            window.set_focus()
            time.sleep(1)
            r = window.rectangle()
            with mss.mss() as s:
                full = s.monitors[0]
                L, T, R, B = max(r.left, full["left"]), max(r.top, full["top"]), min(r.right, full["left"] + full["width"]), min(r.bottom, full["top"] + full["height"])
                img = np.array(s.grab({"left": L, "top": T, "width": R - L, "height": B - T}))[:, :, 2::-1].copy()
            controls = {}
            began = time.time()
            for e in window.descendants():
                if time.time() - began > 60:
                    break
                if e.element_info.control_type not in KINDS or not plain(e.window_text() or ""):
                    continue
                q = e.rectangle()
                if q.right - q.left > 3 and q.bottom - q.top > 3 and q.left >= L and q.top >= T and q.right <= R and q.bottom <= B:
                    controls.setdefault(plain(e.window_text()), []).append((q.left - L, q.top - T, q.right - L, q.bottom - T))
        except Exception as e:
            print(f"APP {name}: could not be measured ({type(e).__name__}: {e})")
            continue
        single = {n: v[0] for n, v in controls.items() if len(v) == 1}
        got = {}
        for rname, read in readers.items():
            t = time.time()
            try:
                pieces = read(img)
            except Exception as e:
                print(f"  {rname}: {type(e).__name__}: {e}")
                pieces = []
            total[rname]["time"].append(time.time() - t)
            for n, (l, tp, rr, b) in single.items():
                found = places(n, pieces)
                ok = "NONE"
                if len(found) == 1:
                    x, y = (found[0][0] + found[0][2]) / 2, (found[0][1] + found[0][3]) / 2
                    ok = "RIGHT" if l <= x <= rr and tp <= y <= b else "WRONG"
                got.setdefault(n, {})[rname] = ok
                total[rname][ok] += 1
        seen = [n for n, g in got.items() if "RIGHT" in g.values()]
        seen_any += len(seen)
        names_all += len(single)
        print(f"APP {name}: picture {img.shape[1]}x{img.shape[0]}, {len(single)} different names, seen by any: {len(seen)}; "
              + "; ".join(f"{rn}: " + ", ".join(f"{sum(g.get(rn) == k for g in got.values())} {k.lower()}" for k in ("RIGHT", "WRONG", "NONE")) for rn in readers))
        for rn in readers:
            wrong = [n for n, g in got.items() if g.get(rn) == "WRONG"]
            missed = [n for n in seen if got[n].get(rn) != "RIGHT"]
            if wrong or missed:
                print(f"    {rn}: wrong {wrong[:8]}; missed {missed[:8]}")
        try:
            window.close()
        except Exception:
            pass
        time.sleep(1)
    print(f"TOTAL {names_all} names, seen by any {seen_any}")
    for rn, t in total.items():
        times = sorted(t["time"]) or [0]
        print(f"TOTAL {rn}: right {t['RIGHT']}, wrong {t['WRONG']}, none {t['NONE']}; time per window: middle {times[len(times) // 2]:.1f} s, longest {times[-1]:.1f} s")


if __name__ == "__main__":
    main()
