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
- **Bengali: Tesseract on a straightened page, checked by EasyOCR** (see below). On its own, EasyOCR **dropped a decimal point: 18.60 was read as 1860**; plain Tesseract lost whole lines on photos.
- Nothing is connected to JARVIS yet.

**A low error rate can hide a dangerous error.** With Tesseract on clean pages, Hindi has the best character score and the worst score on names and numbers. On a *clean* page, "dissolve in **1** litre" was read as "**7** litre" in the ORS instructions. So numbers read from a document must never be used without a person checking them, and any engine must be compared on the names-and-numbers column, not on character error alone.

## Bengali: straighten first, then two readers *(23 Dec 2026, run `51154793463`)*

Tesseract lost lines on photos because of the shadow and the tilt, not the letters. `straighten()` removes both, then Tesseract reads the page as before.

| Bengali, 5 pages | Plain Tesseract | Straightened, then Tesseract |
|---|---|---|
| Names and numbers right, clean | 14 of 15 | **15 of 15** |
| Names and numbers right, simulated photo | 13 of 15 | **14 of 15** |
| Wrong characters, clean / photo | 5.4% / 27.6% | 5.2% / **0.6%** |

The one miss is "৫০০" read as the letters "coo". English on photos also rose from 13 to 17 of 18; PaddleOCR stays the choice there (18). **Clean Hindi got worse**, from 12 to 10 of 15, so this step is for Bengali only.

**Two readers.** A number is believed only when both saw it *on the same line*, because two doses swapped between two drugs is the worst mistake there is. Run `51160269600`, all three scripts, clean and photo together: of 84 numbers both readers agreed on 72, none on the wrong line; 11 would be shown to a person to check; **1 was seen by neither**, so nobody would have known it was there. For Bengali: 21 of 26 agreed, 5 to check. Two readers can also make the same mistake, and a swap inside one line ("75 mg for 10 days" read as "10 mg for 75 days") is still counted as right. So a person must still compare the page with what was read; this only shows where to look first.

Tried and dropped:
- **ApsisNet.** Its package page says MIT, but its own README limits it to non-commercial research. It can't go in a product. It was not run.
- **PaddleOCR finding the lines, Tesseract reading each one.** Worse: 11 of 15 clean, 2 of 15 on photos (run `51117369884`).

## What these numbers are not

- One run over 14 short documents. Differences of one or two items mean little, and "no value misread" on 33 values does not mean none ever will be.
- "Clean" pages are rendered by computer, so they flatter the engine. "Simulated photo" is an artificial tilt, blur, shadow and noise, not a photograph.
- The Hindi and Bengali text was written by the builder and has not been checked by a native reader.
- Missed lines cost Tesseract the most on simulated photos: whole lines were dropped, which is worse than a wrong letter.

## Next

1. More Bengali pages: five are too few to trust one item's difference, and the settings were chosen on these same pages.
2. Public specimen forms and labels, photographed, scored separately.
3. A separate test set for screen text, then PaddleOCR as the resolver's second step (plan 3.2).
4. A native reader for the Hindi and Bengali pages.
