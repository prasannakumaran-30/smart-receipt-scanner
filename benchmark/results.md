# Benchmark results

Dataset: **SROIE** (ICDAR 2019 Robust Reading, Task 3 key-information
extraction) — 626 photographed Malaysian receipts with human-annotated
`total`, `date`, `company` and `address`. 625 have a parseable ground-truth
total and are scored; 1 is skipped.

Metric: **exact match** on the total, to the cent.

Measured 2026-12-01, Tesseract 5.x.

## Headline

| Parser | psm 3 | psm 4 | psm 6 |
|---|---:|---:|---:|
| Original (`findall(r"\d+\.\d{2}")[-1]`) | 14.1% | 16.2% | 13.4% |
| Current (scored label matching) | 48.2% | 49.1% | **55.4%** |

The shipped configuration is **psm 6 + scored label matching: 55.4%**, against
a **13.4%** baseline for the original one-line regex under the same OCR — a
**4.1x** improvement.

## Why psm 6

Page segmentation mode turned out to matter more than expected, and not in the
direction a synthetic test suggested:

| Mode | Meaning | Accuracy |
|---|---|---:|
| 3 | Fully automatic (pytesseract default) | 48.2% |
| 4 | Single column of variable-size text | 49.1% |
| 6 | Single uniform block of text | **55.4%** |

An earlier version defaulted to psm 4 after one hand-made test image showed
psm 3 reading that image column-wise. On real receipts psm 4 is worth only
0.9pp over psm 3, while psm 6 is worth 6.3pp. The synthetic image had led to
the wrong conclusion.

## Ceiling

Of the 279 failures at psm 6, **108** are receipts where OCR never produced
the ground-truth figure anywhere in its output — no parser can recover those.

**The parsing ceiling with this OCR setup is therefore 82.7%.** Current
accuracy is 55.4%, so roughly 27 points remain available to better parsing,
and the remaining 17 points need better OCR (image preprocessing, or a
layout-aware model) rather than better rules.

## Failure breakdown at psm 6

| Cause | Count | Addressable by |
|---|---:|---|
| OCR never produced the true value | 108 | Preprocessing / better OCR |
| True value on a labelled line, wrong line chosen | 97 | Parser scoring |
| True value present but on an unlabelled line | 78 | Parser scoring |

## What the measurements changed

Four things were decided by this benchmark rather than by intuition, and three
of them overturned a prior guess:

1. **Hard-excluding tax lines was an own goal.** Real receipts write the total
   as `TOTAL INCL. GST@6% RM 15.90` or `Total Sales Incl GST 5.90`.
   Blacklisting `gst` discarded the correct line on **125 of 371** failures.
   Replacing vetoes with penalties took accuracy from 46.1% to 54.7%.
2. **Taking the last value on a labelled line beats taking the largest** —
   55.4% vs 53.1%. The amount follows its label, so position wins.
3. **Softening the penalty on rounding/discount lines made things worse**
   (-0.5pp), so it was reverted.
4. **A subtotal is not disqualifying.** When a receipt has no separate total
   line, the subtotal is the total and SROIE annotates it so. Treating
   subtotal as a penalty rather than a veto gained several points, and a unit
   test asserting the opposite was wrong and was corrected.

## Reproducing

SROIE is not redistributed here. Obtain it (for example the mirror at
`github.com/zzzDavid/ICDAR-2019-SROIE`, directory `data/` with `img/` and
`key/`), then:

```bash
# Phase 1: OCR every receipt once and cache the text (~2 min on 2 cores)
python -I benchmark/ocr_cache.py /path/to/SROIE/data cache_psm6.json 6

# Phase 2: score parser variants against the cache (seconds)
python -I benchmark/score.py cache_psm6.json --show-failures 10
```

Phase 1 is separated from phase 2 deliberately: OCR dominates the runtime, so
caching it makes parser iteration fast enough to actually experiment.
