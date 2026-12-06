# Smart Receipt Scanner & Expense Analyzer

Upload a photo of a receipt; the app OCRs it, works out the total, categorizes
the expense, and charts your spending by category.

<a href="docs/media/demo.mp4"><img src="docs/media/demo.gif" alt="Smart Receipt Scanner tour: the landing page, a two-receipt scan, the spending ledger and the benchmark results" width="800"></a>

*20-second tour. [Full video with sound](docs/media/demo.mp4).*

Python · Flask · Tesseract OCR

**Total-extraction accuracy: 61.4% exact match on the SROIE benchmark** (626
real annotated receipt photographs), against 13.4% for the naive regex it
replaced. Full results, failure analysis and the 82.7% OCR ceiling are in
[benchmark/results.md](benchmark/results.md).

## Why the parsing is not just a regex

The obvious way to find a total is to take the last money-looking number in the
OCR text. That is wrong on most real receipts, because the last number is
usually the change:

```
SUBTOTAL   6.48
TAX        0.52
TOTAL      7.00
CASH      10.00
CHANGE     3.00   <- a naive parser returns this
```

So `backend/extract.py` looks for a line *labelled* as the total, strongest
label first (`GRAND TOTAL` beats `TOTAL`), explicitly skips lines like
`SUBTOTAL`, `TAX`, `CASH` and `CHANGE`, and only falls back to a heuristic
(the largest decimal value) when no label is present. It handles `₹`, `$`,
`€`, `£`, `Rs.`, comma thousands (`1,234.56`) and Indian grouping
(`1,23,456.78`).

Categorization in `backend/categorize.py` matches on word boundaries rather
than substrings. Substring matching misfires: `"mart"` is inside `"smart"`, so
a *Smart TV* receipt used to be filed under Groceries.

## Why page segmentation mode matters

Receipts put the label on the left and the amount on the right, often with a
wide gap. Tesseract's default mode (`--psm 3`) can read such a page
**column-wise** — every label first, then every amount — so `TOTAL` and `7.00`
land on different lines and no line-based parser can pair them.

Which mode is actually best was settled by measurement, not by inspection:

| Mode | Meaning | SROIE accuracy |
|---|---|---:|
| 3 | Fully automatic (pytesseract default) | 48.2% |
| 4 | Single column of variable-size text | 49.1% |
| 6 | Single uniform block of text | **55.4%** |

The app defaults to **psm 6**. Worth noting how this went: an earlier version
defaulted to psm 4, reasoning that "a single column of variable-size text" is
literally what a receipt is, on the evidence of one synthetic test image. The
benchmark showed psm 4 is worth only 0.9pp over the default while psm 6 is
worth 6.3pp. The tidy argument was wrong and the measurement corrected it.

Override with `TESSERACT_PSM` if a particular receipt behaves oddly.

## Project layout

```
backend/
  app.py           Flask app factory and routes
  config.py        settings + cross-platform Tesseract discovery
  ocr.py           pytesseract wrapper
  extract.py       total-amount detection
  categorize.py    keyword-based expense categories
  store.py         atomic JSON record of processed receipts
frontend/
  index.html       landing page: a full-screen hero over a looping capture
                   of the app, then the benchmark story
  scan.html        batch drag-and-drop upload, per-file progress, results
  analytics.html   the ledger: summary figures, category line items with a
                   ruled total, spend-per-day and running-total charts,
                   receipt-size distribution and spread, editable table
  config.js        shared API base URL
  site.js          shared reveals, wordmark, hero video, live status dot
  style.css        shared styles: black, white type, one neon accent
  fonts/           Playfair Display + Outfit + Instrument Sans, self-hosted
  media/           the hero's screen-capture loop and its poster frame
scripts/
  audit_a11y.mjs   axe-core accessibility audit (needs Node + Chrome)
tests/             pytest suite (132 tests, +4 real-OCR tests run when
                   Tesseract is installed)
benchmark/         SROIE accuracy benchmark + results
notebooks/         LayoutLMv3 comparison (run on free Colab GPU)
docs/              SRS, design, testing and report documents
```

## Setup

Tesseract must be installed and visible to the app.

| Platform | Install |
|---|---|
| Windows | [UB Mannheim installer](https://github.com/UB-Mannheim/tesseract/wiki) |
| macOS | `brew install tesseract` |
| Debian/Ubuntu | `sudo apt install tesseract-ocr` |

The app finds Tesseract automatically via `PATH` and the usual install
locations. If yours lives somewhere unusual, point at it directly:

```bash
export TESSERACT_CMD="/your/path/to/tesseract"     # Windows: set TESSERACT_CMD=...
```

Then install and run:

```bash
pip install -r backend/requirements.txt
python backend/app.py
```

The backend serves the frontend itself, so visit `http://127.0.0.1:5000/` in
a browser -- one command, one tab, no second server. `/health` reports
whether OCR was found. (`frontend/analytics.html` still also works opened
directly as a file, falling back to `http://127.0.0.1:5000` for the API.)

## Configuration

All optional, all environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `TESSERACT_CMD` | auto-detected | Path to the Tesseract binary |
| `PORT` | `5000` | API port |
| `HOST` | `127.0.0.1` | Bind address |
| `FLASK_DEBUG` | `0` | Set `1` for debug mode |
| `MAX_UPLOAD_BYTES` | `10485760` | Upload size limit (10 MB) |
| `CORS_ORIGINS` | `*` | Comma-separated allowed origins |
| `TESSERACT_PSM` | `6` | Page segmentation mode (see below) |
| `TESSDATA_DIR` | unset | Path to a tessdata dir (no measured gain since decimal repair — see benchmark) |
| `DATA_FILE` | `backend/data.json` | Where processed receipts are recorded |

## API

| Method | Route | Purpose |
|---|---|---|
| `GET` | `/health` | Service status and whether OCR is available |
| `POST` | `/ocr` | Upload `image`; returns amount, category and raw text |
| `GET` | `/analytics` | Count, total, and totals per category |
| `GET` | `/receipts` | The stored records |

`POST /ocr` response:

```json
{
  "amount": 7.0,
  "amount_source": "label",
  "category": "Groceries",
  "raw_text": "GREEN GROCERY MART\nTOTAL 7.00\n..."
}
```

`amount` is `null` when no credible total was found. `amount_source` is
`"label"` when a labelled total line was matched, `"largest"` when the
fallback heuristic was used, and `null` when nothing was found.

Errors: `400` no image / unsupported type / unreadable image,
`413` too large, `503` Tesseract unavailable.

## Tests

```bash
pip install -r backend/requirements-dev.txt
pytest
```

136 tests covering amount parsing, categorization, the JSON store, every
API route, and the frontend's colour tokens, focus styles and page
structure. Four run the full pipeline through a real Tesseract install on a
generated receipt image and skip automatically if Tesseract is missing.

Accessibility is checked separately against a real browser:

```bash
npm install axe-core puppeteer-core
python backend/app.py &
node scripts/audit_a11y.mjs
```

## Privacy

Uploaded images are written to a unique temporary file and deleted in a
`finally` block, so they are removed even if OCR fails. Only the amount,
category and original filename are recorded.

## Limitations

- Categories are keyword rules, not a trained classifier, so an unrecognized
  merchant falls to `Others`.
- OCR quality drives everything; a blurred or skewed photo may yield no total.
- EasyOCR was benchmarked as an alternative engine and lost on accuracy
  (55.4%), speed (7.6s median) and memory (5 GB), so Tesseract stays.
- Accuracy is 61.4%, not 95%. On about 15% of benchmark receipts OCR never
  produces the true figure at all, capping any rule-based parser at 85.3%.
  A fine-tuned LayoutLMv3 was tested and genuinely beats the rules on clean
  text (96.0% vs 86.5%), but that number uses the dataset's corrected OCR,
  not Tesseract's — the real deployed gain is unmeasured, so it isn't shipped.
  See `benchmark/results.md` for the full comparison.
- Categories are keyword rules with no quantitative evaluation — unlike total
  extraction, this part is still unmeasured.
- The JSON store is single-process and has no auth. It suits a local demo, not
  concurrent users.
