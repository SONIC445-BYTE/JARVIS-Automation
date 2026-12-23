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


from platform_adapters.by_picture import _paddle_reader as rapid, _windows_reader as windows, look_for, places  # noqa: E402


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
    order = [*readers, "both"] if {"_paddle_reader", "_windows_reader"} <= set(readers) else list(readers)
    total = {r: {"RIGHT": 0, "WRONG": 0, "NONE": 0, "time": []} for r in order}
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
        got, pieces_of = {}, {}
        for rname, read in readers.items():
            t = time.time()
            try:
                pieces = read(img)
            except Exception as e:
                print(f"  {rname}: {type(e).__name__}: {e}")
                pieces = []
            total[rname]["time"].append(time.time() - t)
            pieces_of[rname] = pieces
        for rname in order:
            for n, (l, tp, rr, b) in single.items():
                found = places(n, pieces_of[rname]) if rname != "both" else look_for(n, [pieces_of["_windows_reader"], pieces_of["_paddle_reader"]])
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
              + "; ".join(f"{rn}: " + ", ".join(f"{sum(g.get(rn) == k for g in got.values())} {k.lower()}" for k in ("RIGHT", "WRONG", "NONE")) for rn in order))
        for rn in order:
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
