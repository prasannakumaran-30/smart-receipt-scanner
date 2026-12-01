"""Thin wrapper around pytesseract.

Kept separate from the Flask layer so the parsing and categorization logic can
be unit-tested without Tesseract installed, and so the binary path is resolved
in exactly one place.
"""
import pytesseract
from PIL import Image, UnidentifiedImageError

import config


class OcrUnavailable(RuntimeError):
    """Raised when the Tesseract binary cannot be located or run."""


class InvalidImage(ValueError):
    """Raised when the uploaded bytes are not a readable image."""


_configured = False


def configure():
    """Point pytesseract at the Tesseract binary. Safe to call repeatedly."""
    global _configured
    path = config.find_tesseract()
    if path:
        pytesseract.pytesseract.tesseract_cmd = path
    _configured = True
    return path


def is_available():
    """True when Tesseract can actually be invoked."""
    if not _configured:
        configure()
    if config.find_tesseract() is None:
        return False
    try:
        pytesseract.get_tesseract_version()
        return True
    except Exception:
        return False


def image_to_text(image_path, psm=None):
    """OCR an image file and return the raw text.

    `psm` overrides the configured page segmentation mode. See
    config.TESSERACT_PSM for why the default is 4 rather than Tesseract's own
    default of 3.

    Raises InvalidImage for unreadable files and OcrUnavailable when
    Tesseract itself is missing or broken.
    """
    if not _configured:
        configure()

    mode = psm if psm is not None else config.TESSERACT_PSM
    cfg = f"--psm {mode}"
    if config.TESSDATA_DIR:
        cfg += f' --tessdata-dir "{config.TESSDATA_DIR}"'

    try:
        with Image.open(image_path) as img:
            img.load()
            return pytesseract.image_to_string(img, config=cfg)
    except (UnidentifiedImageError, OSError) as exc:
        raise InvalidImage(f"not a readable image: {exc}") from exc
    except pytesseract.TesseractNotFoundError as exc:
        raise OcrUnavailable(
            "Tesseract is not installed or not on PATH. Install it and/or set "
            "the TESSERACT_CMD environment variable."
        ) from exc
