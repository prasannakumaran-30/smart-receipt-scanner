# Testing Document

Testing is automated with `pytest`. Run the suite from the project root:

```bash
pip install -r backend/requirements-dev.txt
pytest
```

All 59 tests pass. The five end-to-end tests invoke a real Tesseract install
and skip automatically when Tesseract is absent, so the suite stays green on
machines without OCR.

## Original test cases

The four cases below were specified during design. Each is now backed by a
named automated test rather than a manual check.

| # | Input | Expected | Automated test | Status |
|---|---|---|---|---|
| 1 | Valid receipt image | Text, amount and category extracted | `test_api.py::test_end_to_end_real_ocr_finds_total_not_change` | Pass |
| 2 | Blank image | No amount found | `test_api.py::test_end_to_end_blank_image_finds_no_amount` | Pass |
| 3 | Groceries receipt | Category is `Groceries` | `test_api.py::test_end_to_end_real_ocr_categorizes_groceries` | Pass |
| 4 | No file uploaded | Error response | `test_api.py::test_missing_file_returns_400` | Pass |

Case 2 note: the API returns `"amount": null` rather than the string
`"Not found"`. The frontend renders that as "Not found"; keeping the JSON
field numeric-or-null means callers do not have to parse a sentinel string.

## Coverage by area

| File | Tests | What is covered |
|---|---|---|
| `test_extract.py` | 20 | Total detection: labelled totals, `GRAND TOTAL` precedence, `SUBTOTAL`/`TAX`/`CASH`/`CHANGE` exclusion, currency symbols, comma and Indian digit grouping, integer totals, largest-value fallback, empty and text-only input, rejection of zero |
| `test_categorize.py` | 12 | All seven categories, `Others` default, case insensitivity, score-based tie-breaking, and the word-boundary regression (`"mart"` inside `"smart"`) |
| `test_store.py` | 10 | Record creation with id and timestamp, per-category aggregation, skipping records without amounts, rejecting booleans as amounts, corrupt and non-list JSON recovery, atomic writes leaving no temp files |
| `test_api.py` | 17 | `/health`, `/ocr`, `/analytics`, `/receipts`; missing file, empty filename, disallowed extension, non-image with image extension, oversized upload (413), OCR unavailable (503), guaranteed temp-file deletion, and three real-OCR end-to-end runs |

## Regression tests of note

**Total vs change.** `test_total_wins_over_change_and_cash` pins the bug that
motivated the parser rewrite. Given a receipt ending in `CHANGE 3.00`, the
original `re.findall(r"\d+\.\d{2}", text)[-1]` returned `3.00`. The test
asserts `7.00`.

**Substring category match.** `test_substring_false_positive_is_not_groceries`
pins the categorization bug: `"mart"` is a substring of `"smart"`, so a
`SMART TV` receipt was categorized as Groceries.

**Column-wise OCR.** `test_wide_column_receipt_still_pairs_label_with_amount`
and `test_default_psm_is_four_not_three` pin the page segmentation bug.
Tesseract's default psm 3 reads a wide-gap receipt column-wise, separating
`TOTAL` from `7.00` so the total cannot be found. The app defaults to psm 4.

**Image retention.** `test_uploaded_image_is_not_retained` asserts the
temporary file is gone after the request, satisfying NFR4. The original code
used a fixed `temp.jpg` and would leak it whenever OCR raised.

## Not covered

- Browser-level UI testing; the frontend is exercised manually.
- Concurrent writes to the JSON store, which is single-process by design.
- OCR accuracy across fonts, lighting and skew, which depends on Tesseract
  rather than this code.
