"""Configuration for the Smart Receipt Scanner backend.

Every value can be overridden with an environment variable so the app runs
unchanged on Windows, macOS and Linux.
"""
import os
import shutil

# Where Tesseract lives. If TESSERACT_CMD is unset we look for it on PATH,
# then fall back to the common per-platform install locations.
_WINDOWS_DEFAULTS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
)
_UNIX_DEFAULTS = (
    "/usr/bin/tesseract",
    "/usr/local/bin/tesseract",
    "/opt/homebrew/bin/tesseract",
)


def find_tesseract():
    """Return a usable tesseract path, or None if we cannot find one.

    Order: TESSERACT_CMD env var, then PATH, then per-platform defaults.
    Returning None is not fatal -- the app still starts and reports the
    problem on /health, so the analytics page keeps working without OCR.
    """
    configured = os.environ.get("TESSERACT_CMD")
    if configured:
        return configured

    on_path = shutil.which("tesseract")
    if on_path:
        return on_path

    for candidate in _WINDOWS_DEFAULTS + _UNIX_DEFAULTS:
        if os.path.isfile(candidate):
            return candidate

    return None


# Uploads we are willing to accept.
ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".webp"}
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", 10 * 1024 * 1024))  # 10 MB

# Where processed receipts are recorded for the analytics page.
DATA_FILE = os.environ.get(
    "DATA_FILE",
    os.path.join(os.path.dirname(os.path.abspath(__file__)), "data.json"),
)

# Comma-separated list of allowed CORS origins, or "*" for any.
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*")

# Tesseract page segmentation mode.
#
# pytesseract defaults to psm 3 (fully automatic). On a receipt with wide gaps
# between label and amount, psm 3 can read the page COLUMN-wise -- every label
# first, then every amount -- so "TOTAL" and "7.00" land on different lines and
# cannot be paired.
#
# The default here is chosen by measurement, not intuition. Exact-match
# accuracy for total extraction over the 626-receipt SROIE benchmark
# (see benchmark/README.md):
#
#     psm 3 (Tesseract default) ... 48.2%
#     psm 4 ("single column")   ... 49.1%
#     psm 6 ("uniform block")   ... 55.4%   <- default
#
# psm 6 wins by 6.3 points. An earlier version of this file defaulted to psm 4
# on the strength of a single synthetic test image; the benchmark showed that
# was the wrong call.
TESSERACT_PSM = os.environ.get("TESSERACT_PSM", "6")

# Optional path to a tessdata directory, passed to Tesseract as
# --tessdata-dir (for example a copy of tessdata_best).
#
# History worth keeping: tessdata_best's full-accuracy model first measured
# +4.6pp over the distro's fast model (55.4% -> 60.0%, p = 0.016). Once the
# parser learned to repair OCR decimal misreads ("7,56", "14-10"), that gap
# vanished -- 61.4% vs 61.6%, p = 1.0. Its advantage had been almost entirely
# better decimal points. The fast model is now as accurate and 2-4x quicker,
# so this is left unset by default. See benchmark/results.md.
TESSDATA_DIR = os.environ.get("TESSDATA_DIR", "")
