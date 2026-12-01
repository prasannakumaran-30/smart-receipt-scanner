# Benchmark

Measures how often the app extracts the correct total from a real receipt,
using the SROIE dataset (626 annotated receipt photographs).

**Current result: 61.4% exact match, against 13.4% for the original regex.**
See [results.md](results.md) for the full table, the failure breakdown, the
82.7% ceiling imposed by OCR quality, and a negative result: nine image
preprocessing variants were measured and none helped, so none was shipped.

## Why this exists

Before this, "it extracts totals" rested on a handful of hand-made test
images. Those images were clean, synthetic, and — as the benchmark showed —
actively misleading: they led to picking the wrong Tesseract page
segmentation mode and to a tax-line exclusion rule that was throwing away the
correct answer on a third of failures.

## Scripts

| Script | Purpose |
|---|---|
| `ocr_cache.py` | OCR every receipt once, cache the text to JSON |
| `score.py` | Score parser variants against the cache, report accuracy |
| `prep.py` | Image preprocessing variants to test |
| `ocr_prep.py` | OCR under a given preprocessing variant |
| `compare.py` | Paired McNemar comparison of a variant against a baseline |
| `ocr_model.py` | OCR with a chosen tessdata model directory |
| `ocr_easy.py` | OCR with EasyOCR, regrouped into rows, with per-image latency |
| `latency.py` | Time every engine on the same sample, with peak memory |
| `label_sroie.py` | Word-level BIO labels for LayoutLMv3 (used by the notebook) |

Usage is in [results.md](results.md#reproducing).
