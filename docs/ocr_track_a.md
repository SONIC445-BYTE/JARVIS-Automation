# Reading printed documents: Track A measurement

**Preliminary.** 14 invented documents (labels, inserts, blank forms, notices), no patient data, no handwriting. This does **not** satisfy the plan's 3.3 test, which needs 20 real clinical documents and stays blocked on consent. It is about documents only; reading the *screen* (3.2) needs its own test set.

Run `51095387948`, `tools/ocr_eval/run.py`. All three engines read the same pages, free, offline, without a graphics card.

## Drug names and numbers read right, in any digits

| Script | Page | Tesseract | PaddleOCR | EasyOCR |
|---|---|---|---|---|
| English (18) | clean | 17 | **18** | 17 |
| English (18) | simulated photo | 13 | **18** | 16 |
| Hindi (15) | clean | 12 | **15** | **15** |
| Hindi (15) | simulated photo | 11 | **15** | **15** |
| Bengali (15) | clean | **14** | no model | 11 |
| Bengali (15) | simulated photo | **13** | no model | 11 |
| Seconds per page | | 0.1-0.2 | 0.5-1.0 | 1.5-2.8 |

This accepts Hindi or Bengali digits for the same number ("५००" for "500"). Spacing and dots still count as errors: Tesseract's "1g" for "1 g" is its one miss on clean English, and two of EasyOCR's four Bengali misses are "mg" written without its dots. Three of the 14 pages have no names or numbers to score, so these counts rest on 11 pages (7 for PaddleOCR). Counted strictly, in the digits printed on the page, Hindi is PaddleOCR 14 and 13 of 15, EasyOCR 8 and 8.

## Wrong characters

| Script | Page | Tesseract | PaddleOCR | EasyOCR |
|---|---|---|---|---|
| English | clean / photo | 6.9% / 22.7% | 8.2% / 7.3% | 9.9% / 10.1% |
| Hindi | clean / photo | 2.2% / 6.3% | 1.4% / 1.4% | 4.1% / 4.1% |
| Bengali | clean / photo | 5.4% / 27.6% | - | 4.6% / 1.8% |

On clean pages the English error is almost all one blank form, whose dotted lines count as characters. On the photos, Tesseract also lost much of the notice page (33% wrong).

## What to use

- **English and Hindi: PaddleOCR** (PP-OCRv5 mobile). It misread no value here, and tilt and blur barely affected it.
- **Bengali: nothing is good enough yet.** EasyOCR has the lower letter error on photos but **dropped a decimal point: 18.60 was read as 1860**, and misread a batch number. Tesseract kept the decimal but lost whole lines on photos. Next to try: ApsisNet, a Bengali model reported to beat both in its own paper.
- Nothing is connected to JARVIS yet.

**A low error rate can hide a dangerous error.** With Tesseract on clean pages, Hindi has the best character score and the worst score on names and numbers. On a *clean* page, "dissolve in **1** litre" was read as "**7** litre" in the ORS instructions. So numbers read from a document must never be used without a person checking them, and any engine must be compared on the names-and-numbers column, not on character error alone.

## What these numbers are not

- One run over 14 short documents. Differences of one or two items mean little, and "no value misread" on 33 values does not mean none ever will be.
- "Clean" pages are rendered by computer, so they flatter the engine. "Simulated photo" is an artificial tilt, blur, shadow and noise, not a photograph.
- The Hindi and Bengali text was written by the builder and has not been checked by a native reader.
- Missed lines cost Tesseract the most on simulated photos: whole lines were dropped, which is worse than a wrong letter.

## Next

1. A Bengali engine (ApsisNet) on the same pages.
2. Public specimen forms and labels, photographed, scored separately.
3. A separate test set for screen text, then PaddleOCR as the resolver's second step (plan 3.2).
4. A native reader for the Hindi and Bengali pages.
