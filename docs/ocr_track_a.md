# Reading printed documents: first Track A measurement

> **Scores being redone.** The independent review found that the first scorer could count a wrong reading as right (a wrong unit, "500O", swapped doses). It is fixed; the names-and-numbers column below is from the OLD scorer and is too generous. The "1 litre" read as "7" finding stands.

**Preliminary.** 14 invented documents (labels, inserts, blank forms, notices), no patient data, no handwriting. This does **not** satisfy the plan's 3.3 test, which needs 20 real clinical documents and stays blocked on consent. It is about documents only; reading the *screen* (3.2) needs its own test set.

Run `51042991564`, `tools/ocr_eval/run.py`, engine: Tesseract (free, runs on an ordinary PC).

| Script | Page | Wrong characters | Drug names and numbers read exactly |
|---|---|---|---|
| English | clean | 6.9% | 16 of 16 |
| English | simulated photo | 22.7% | 12 of 16 |
| Hindi | clean | 2.2% | 10 of 13 |
| Hindi | simulated photo | 6.3% | 10 of 13 |
| Bengali | clean | 5.4% | 13 of 13 |
| Bengali | simulated photo | 27.6% | 12 of 13 |

**A low error rate can hide a dangerous error.** Hindi has the best character score and the worst score on numbers. On a *clean* page, "dissolve in **1** litre" was read as "**7** litre" in the ORS instructions. So numbers read from a document must never be used without a person checking them, and any engine must be compared on the names-and-numbers column, not on character error alone.

## What these numbers are not

- One run over 14 short documents. Differences of one or two items mean little.
- "Clean" pages are rendered by computer, so they flatter the engine. "Simulated photo" is an artificial tilt, blur, shadow and noise, not a photograph.
- The English character error is inflated by blank-form underscores, which the engine reads differently.
- The Hindi and Bengali text was written by the builder and has not been checked by a native reader.
- Missed lines cost the most on simulated photos: whole lines were dropped, which is worse than a wrong letter.

## Next

1. PaddleOCR's Devanagari model on the same pages (Hindi baseline to beat, Planner row 37). No PaddleOCR Bengali model was found.
2. Public specimen forms and labels, photographed, scored separately.
3. A separate test set for screen text.
