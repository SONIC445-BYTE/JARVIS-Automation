"""Reads the words in a picture; a program of its own, started by by_picture.py.

In:  "height width\\n", then the picture (3 bytes for each point, red first).
Out: one line for each picture: for each reader, a list of [text, left, top, right, bottom].

Why its own program: Windows' reader brings an older system library with it, and
if that is loaded first, PaddleOCR's engine crashes everything (seen on Windows,
run 51252063161). So the engine is loaded first here, and if it still crashes,
JARVIS goes on.
"""
from __future__ import annotations

import json
import os
import sys


def windows():
    import asyncio

    import numpy as np
    from winrt.windows.globalization import Language
    from winrt.windows.graphics.imaging import BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.security.cryptography import CryptographicBuffer
    engine = OcrEngine.try_create_from_language(Language("en-US")) or OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        raise RuntimeError("no reading language installed")

    def read(img) -> list:
        h, w = img.shape[:2]
        bgra = np.dstack([img[:, :, ::-1], np.full((h, w), 255, np.uint8)]).tobytes()
        bmp = SoftwareBitmap.create_copy_from_buffer(CryptographicBuffer.create_from_byte_array(bgra), BitmapPixelFormat.BGRA8, w, h)

        async def go():
            return await engine.recognize_async(bmp)
        return [(x.text, x.bounding_rect.x, x.bounding_rect.y, x.bounding_rect.x + x.bounding_rect.width, x.bounding_rect.y + x.bounding_rect.height)
                for line in asyncio.run(go()).lines for x in line.words]
    return read


def paddle():
    from rapidocr_onnxruntime import RapidOCR  # PaddleOCR's models, inside the package: nothing is downloaded
    engine = RapidOCR()

    def read(img) -> list:
        out, _ = engine(img[:, :, ::-1])
        return [(t, min(p[0] for p in box), min(p[1] for p in box), max(p[0] for p in box), max(p[1] for p in box)) for box, t, _ in out or []]
    return read


def main() -> None:
    answers = os.fdopen(os.dup(1), "wb")
    os.dup2(2, 1)  # anything a library prints must not get into the answers
    import numpy as np
    readers = []
    for make in (paddle, windows):  # this order: see above
        try:
            readers.append(make())
        except Exception as e:
            print(f"{make.__name__}: {type(e).__name__}: {e}", file=sys.stderr)
    while True:
        head = sys.stdin.buffer.readline().split()
        if len(head) != 2:
            return
        h, w = map(int, head)
        img = np.frombuffer(sys.stdin.buffer.read(h * w * 3), np.uint8).reshape(h, w, 3)
        out = []
        for read in readers:
            try:
                out.append([[str(t), *map(float, box)] for t, *box in read(img)])
            except Exception as e:
                print(f"{type(e).__name__}: {e}", file=sys.stderr)
        answers.write(json.dumps(out).encode() + b"\n")
        answers.flush()


if __name__ == "__main__":
    main()
