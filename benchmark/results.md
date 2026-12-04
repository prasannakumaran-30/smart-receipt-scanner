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

---

# Preprocessing experiment (negative result)

**Question:** 108 of 626 receipts fail because OCR never emits the true
figure. Can standard image preprocessing recover them?

**Answer: no.** Nine variants were measured; none beat the shipped pipeline
at the 5% level, and one was significantly worse. **No preprocessing was
added to the app as a result.**

## Method

Each variant re-OCRs all 626 receipts at psm 6, then the same parser scores
the output. Because every variant runs on the *same* receipts, variants are
compared with a **paired McNemar test** rather than by eyeballing accuracy —
on 625 samples one standard error is about 2pp, so a 1–2pp gap is noise.
`fixed` counts receipts the variant got right that the baseline got wrong;
`broke` counts the reverse.

## Results

Baseline: shipped pipeline (PIL load, psm 6) — **55.4%**, 1 SE = 2.0pp.

| Variant | Accuracy | Δ | fixed | broke | p | Verdict |
|---|---:|---:|---:|---:|---:|---|
| `none` (cv2 load) | 57.3% | +1.9pp | 37 | 25 | 0.162 | no real difference |
| `gray` | 56.5% | +1.1pp | 34 | 27 | 0.443 | no real difference |
| `upscale_otsu` | 55.5% | +0.2pp | 57 | 56 | 1.000 | no real difference |
| `adaptive` | 55.8% | +0.5pp | 68 | 65 | 0.862 | no real difference |
| `upscale2` | 53.9% | −1.4pp | 44 | 53 | 0.417 | no real difference |
| `otsu` | 52.8% | −2.6pp | 43 | 59 | 0.137 | no real difference |
| `deskew_otsu` | 52.3% | −3.0pp | 45 | 64 | 0.084 | no real difference |
| `upscale_denoise_otsu` | 53.4% | −1.9pp | 60 | 72 | 0.338 | no real difference |
| `denoise_otsu` | 49.8% | −5.6pp | 63 | 98 | **0.007** | **worse** |

## Reading it

**Preprocessing shuffles which receipts work; it does not improve the total.**
`adaptive` is the clearest case: it fixed 68 receipts and broke 65, for a net
change of nothing. High churn, zero gain. Several variants look mildly
positive or negative, but none survives a paired test.

This is the expected outcome in hindsight. Tesseract 5 is LSTM-based and does
its own binarization and normalization internally; the advice to threshold,
denoise and deskew dates from Tesseract 3's pattern-matching era. Aggressive
binarization destroys information the LSTM would have used, which is why
`denoise_otsu` — the most aggressive variant — is the only significantly
*worse* result.

## Consequence

The 108 OCR-ceiling receipts are not reachable with classic preprocessing. The
remaining headroom splits into:

- **~27pp** available to better parsing rules (the true value is in the OCR
  text but the wrong line is chosen, or the line carries no label).
- **~17pp** that needs a fundamentally different reader — a layout-aware
  model such as LayoutLMv3 or Donut, which consumes the image and its
  geometry rather than a flat string.

## Reproducing

```bash
python benchmark/ocr_prep.py /path/to/SROIE/data adaptive prep_adaptive.json 6
python -I benchmark/compare.py cache_psm6.json prep_adaptive.json
```

`benchmark/prep.py` holds the variants; add to `VARIANTS` to test another.

---

# The parser is not the bottleneck — OCR is

Measured while preparing the LayoutLMv3 comparison, on a fixed 80/20 split
(500 train / 126 test, seed 42). Both rows use the **same parser**; only the
text it reads differs.

| System | OCR source | Exact match |
|---|---|---:|
| Rules (shipped app) | Tesseract, psm 6 | 58.7% |
| Rules | dataset's corrected OCR | **83.3%** |

**OCR quality is worth 24.6 percentage points with the parser held constant.**

## What this means

The parser is close to done. Given text that actually contains the total, it
finds it 83.3% of the time, which sits essentially at the 82.7% ceiling
computed earlier by a completely different method (counting receipts where
Tesseract emitted the true figure anywhere). Two independent measurements
landing in the same place is a good sign both are right.

So the ~27pp previously attributed to "better parsing rules" was largely
mis-attributed. Most of it is not reachable by rules at all: those receipts
fail because Tesseract never read the digits correctly, and the parser is
already extracting nearly everything extractable from what it is given.

## Consequence for the roadmap

This inverts the priority order:

1. **Better OCR is the highest-leverage change** — up to +24.6pp, and it
   needs no model training. Worth measuring: PaddleOCR, EasyOCR, docTR, or
   Tesseract with a receipt-tuned configuration. The existing harness scores
   any of them by swapping the OCR step.
2. **A layout-aware model (LayoutLMv3) is a smaller win than it appeared.**
   Fed the same clean OCR, it would have to beat 83.3%, not 58.7%. The
   headline "model beats rules by 25 points" would be almost entirely an OCR
   artifact.
3. **More parsing rules are now the lowest priority** — there are roughly
   16pp left on clean text, and some of that is SROIE's own labelling
   inconsistency (subtotal annotated as total).

The LayoutLMv3 notebook still runs all three comparisons, because confirming
that 3 ≈ 2 is itself the result worth having: it would show the remaining
problem is reading the image, not interpreting the text.


---

# The full-accuracy Tesseract model (superseded — see next section)

Linux distributions ship Tesseract's **"fast" integer-quantised** language
model — about 4 MB, and on this machine dated 2019. The `tessdata_best`
float model is about 15 MB. Swapping it in is a config change, no code.

| Model | Size | Exact match | Δ | fixed | broke | p |
|---|---:|---:|---:|---:|---:|---:|
| fast (distro default) | 4 MB | 55.4% | — | — | — | — |
| **tessdata_best** | 15 MB | **60.0%** | **+4.6pp** | 83 | 54 | **0.016** |

**The first change this session to pass a paired significance test as an
improvement.** Everything else measured either made no difference or was
worse.

It also lifts the ceiling, because fewer receipts lose their digits entirely:

| Model | Correct | OCR never saw the value | Ceiling |
|---|---:|---:|---:|
| fast | 55.4% | 17.3% | 82.7% |
| tessdata_best | 60.0% | 15.2% | 84.8% |

## Cost

Roughly 2–4x slower per image (626 receipts took 8 minutes on 2 cores versus
about 2). Per receipt that is ~0.3s to ~1.2s, still well inside the
5-second budget in `docs/SRS.md`.

## Shipped as

`TESSDATA_DIR`, passed through to Tesseract as `--tessdata-dir`. Unset, the
app uses the system model and behaves exactly as before, so this is opt-in
rather than a new install requirement. `/health` reports the active value, and
a unit test asserts the flag actually reaches Tesseract — without it the gain
would silently not happen.

## Install

```bash
git clone --depth 1 --filter=blob:none --sparse \
  https://github.com/tesseract-ocr/tessdata_best.git
cd tessdata_best && git sparse-checkout set --skip-checks eng.traineddata
export TESSDATA_DIR="$PWD"
```


---

# Decimal repair and tax word order — and why tessdata_best stopped mattering

Two parser rules, both found by reading EasyOCR's failures.

**1. OCR decimal misreads.** OCR engines read the decimal point as a comma or
hyphen: `7,56`, `#7,60`, `14-10`. A separator followed by exactly two final
digits cannot be a thousands group — those are three digits, and Indian
grouping (`1,23,456`) also ends in three — so it is repaired to a point.
Sequences that continue with another separator are left alone, so dates
(`25-12-2018`) do not become phantom amounts.

**2. Tax word order.** Once `1,97` became parseable, the line
`GST @6% INCLUDED IN TOTAL RM 1,97` started beating the real total, because it
contains "total". Its subject is the tax. `TOTAL INCL. GST` (total first) keeps
the tax-qualifier discount; `GST ... TOTAL` (tax first) does not.

## Results (paired against the previous parser, same OCR)

| OCR | Before | After | fixed | broke | p |
|---|---:|---:|---:|---:|---:|
| Tesseract fast, psm 6 (**default**) | 55.4% | **61.4%** | 38 | 0 | <0.0001 |
| Tesseract best, psm 6 | 60.0% | 61.6% | 10 | 0 | 0.002 |
| Tesseract fast, psm 4 | 49.1% | 53.0% | 24 | 0 | <0.0001 |
| Tesseract fast, psm 3 | 48.2% | 52.6% | 29 | 1 | <0.0001 |

## tessdata_best is no longer worth it

Re-comparing the two Tesseract models under the new parser:

| Model | Exact match | fixed | broke | p |
|---|---:|---:|---:|---:|
| fast (distro default) | 61.4% | — | — | — |
| tessdata_best | 61.6% | 60 | 59 | 1.000 |

Pure churn. **tessdata_best's earlier +4.6pp was almost entirely better
decimal points**, which the parser now repairs for free. A few lines of regex
made a 2–4x slower model swap redundant, so `TESSDATA_DIR` stays supported but
unset, and the fast model remains the default.

The earlier section recommending tessdata_best is left in place, marked
superseded, because the sequence is the useful part: the model swap was a real
significant win *at the time*, and only a later measurement showed what it was
actually fixing.

## Ceiling with repair applied

| Model | Correct | OCR never saw the value | Ceiling |
|---|---:|---:|---:|
| fast | 61.4% | 14.7% | 85.3% |
| tessdata_best | 61.6% | 15.2% | 84.8% |

## Caveat: these rules are tuned in-sample

Every parser rule here was designed by reading failures from this same
benchmark, so the numbers are in-sample and probably somewhat optimistic. As a
partial check, the gain on the notebook's held-out seed-42 split (126
receipts) is similar in size to the gain on the other 499: +7.2pp vs +5.6pp on
the fast model, +1.6pp vs +1.6pp on tessdata_best. That is reassuring but not
airtight, since some of the failures studied may have come from that split.

**Future parser changes should be designed on the 500-receipt train split only
and scored once on the 126-receipt test split**, so the reported number is a
genuine out-of-sample estimate.


---

# EasyOCR: slower, heavier, and less accurate (negative result)

Tested whether a different recognition engine could recover the receipts
where Tesseract never reads the total. EasyOCR's boxes were regrouped into
visual rows by geometry before parsing, so the parser saw lines comparable to
Tesseract's — otherwise the comparison would be unfair to EasyOCR.

## Accuracy (paired, same parser, all 625 receipts)

| OCR | Exact match | fixed | broke | p | Verdict |
|---|---:|---:|---:|---:|---|
| Tesseract fast, psm 6 (**default**) | **61.4%** | — | — | — | — |
| Tesseract best, psm 6 | 61.6% | 60 | 59 | 1.000 | no real difference |
| EasyOCR 1.7.2, CPU | 55.4% | 78 | 116 | 0.008 | **worse** |

The reason is visible in the ceiling. EasyOCR fails to produce the total's
digits anywhere on **25.0%** of receipts, against **15.2%** for Tesseract fast.
It also misreads decimal points far more often (`14-10`, `7,60`) — reading
its failures is what produced the decimal-repair rule above, which turned out
to help Tesseract more than EasyOCR.

## Speed and footprint (same 40 receipts, sequential, idle machine, 2 cores)

| Engine | Median | p90 | Peak memory |
|---|---:|---:|---:|
| Tesseract fast | 0.43s | 1.41s | 377 MB |
| Tesseract best | 1.19s | 2.40s | 386 MB |
| EasyOCR (CPU) | 7.60s | 21.1s | 5,235 MB |

Plus a ~2.5 GB PyTorch install. Against `docs/SRS.md`, EasyOCR breaks NFR1
(OCR within 5 seconds) at the median and NFR3 (runs on a 4 GB machine)
outright.

## Decision

Not shipped, not even as an optional backend. A pluggable backend was only
worth its complexity if the second engine won on accuracy; it lost on every
axis measured.

## One thing worth noting for later

The engines fail on *different* receipts. Tesseract alone gets 116 right that
EasyOCR misses, and EasyOCR gets 78 that Tesseract misses. Picking whichever
is right, if one could tell, would score **73.9%**. Nobody can tell from the
output alone, so this is an upper bound for an ensemble, not a result — but it
shows the OCR errors are not simply "hard receipts". A cheap agreement check
(run both, trust the answer when they agree) might be worth a look, at the
cost of EasyOCR's footprint.

## Reproducing

```bash
python benchmark/ocr_easy.py /path/to/SROIE/data easy.json      # ~1 hour on 2 cores
python -I benchmark/compare.py cache_psm6.json easy.json
python benchmark/latency.py /path/to/SROIE/data 40 [/path/to/tessdata_best]
```

---

# LayoutLMv3: a genuine win over rules, but OCR still dominates

The notebook comparison planned in the previous section
(`notebooks/layoutlm_sroie.ipynb`) has now been run. Same 500/126 split, seed
42, as the OCR-bottleneck measurement above.

| # | System | OCR source | Exact match |
|---|---|---|---:|
| 1 | Rules (shipped app) | Tesseract, psm 6 | 65.9% |
| 2 | Rules | dataset's corrected OCR | 86.5% |
| 3 | LayoutLMv3 (fine-tuned) | dataset's corrected OCR | **96.0%** |

(Row 1 reads 65.9% here, not 61.4%, because this is the 126-receipt test
split rather than all 625 — the earlier section flagged this variance would
happen.)

## The prediction was wrong, in the interesting direction

The previous section guessed that 3 ≈ 2 — that a layout-aware model, fed the
same clean text as the rules, would add little beyond what the rules already
extract. It didn't hold: **LayoutLMv3 beats the rules by 9.5 points even on
identical input** (96.0% vs 86.5%). The model is doing something the regex
parser structurally cannot — reading position and layout, not just token
order — and that is worth more than expected.

It does not overturn the bigger finding, though. **OCR quality is still the
larger lever**: going from Tesseract to clean OCR with the parser held
constant is worth 20.6 points (65.9% → 86.5%); going from rules to a model on
top of that clean OCR is worth a further 9.5. Both matter, but OCR matters
more.

## Why it isn't shipped

96.0% is an upper bound, not a deployable number. LayoutLMv3 here consumes
the dataset's human-corrected word boxes — the same clean input row 2 also
used. A deployed version would have to feed it Tesseract's own OCR text and
box coordinates, which are noisier on both axes than what was measured here.
The real end-to-end gain from wiring it into the app is unmeasured and likely
smaller than 9.5pp, possibly much smaller, since Tesseract's own box
detection was never evaluated as model input.

Against that unknown upside: a ~500MB model, meaningfully slower CPU
inference than the regex parser, and no GPU in the deployment target. For a
single-process local tool, that trade isn't worth making on a number that
hasn't actually been measured end-to-end.

**Not shipped.** The finding is reported here because it changes the earlier
prediction, not because it changes the roadmap: OCR quality remains the
highest-leverage next step.

## Reproducing

```
notebooks/layoutlm_sroie.ipynb   # run on a free Colab T4, ~30-45 min
```

Pin `transformers==4.57.6` in the notebook's dependency cell. The notebook
originally used `transformers>=4.40`, which now resolves to a 5.x release
that dropped the `warmup_ratio` argument from `TrainingArguments` — a fresh
Colab runtime will fail with `TypeError: unexpected keyword argument
'warmup_ratio'` until the version is pinned.
