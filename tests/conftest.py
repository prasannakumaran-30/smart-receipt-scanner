"""Shared fixtures.

Every test gets its own DATA_FILE in a tmp directory, so the suite never
reads or writes the developer's real backend/data.json.
"""
import os
import sys

import pytest
from PIL import Image, ImageDraw, ImageFont

BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend")
if BACKEND not in sys.path:
    sys.path.insert(0, BACKEND)

import config  # noqa: E402
import app as app_module  # noqa: E402
import ocr  # noqa: E402


@pytest.fixture(autouse=True)
def isolated_store(tmp_path, monkeypatch):
    """Point the JSON store at a throwaway file for the duration of a test."""
    monkeypatch.setattr(config, "DATA_FILE", str(tmp_path / "data.json"))
    yield


@pytest.fixture
def client():
    flask_app = app_module.create_app()
    flask_app.config.update(TESTING=True)
    with flask_app.test_client() as test_client:
        yield test_client


# Pillow's built-in bitmap font is far too small for Tesseract to read
# reliably -- it merges "TOTAL 7.00" into "TOTAL700". Render with a real
# scalable monospace font instead, trying the usual locations per platform.
_FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/liberation/LiberationMono-Regular.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
    "/Library/Fonts/Courier New.ttf",
    "/System/Library/Fonts/Menlo.ttc",
    r"C:\Windows\Fonts\consola.ttf",
)


def _receipt_font(size=24):
    for candidate in _FONT_CANDIDATES:
        if os.path.isfile(candidate):
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue
    return None


@pytest.fixture
def receipt_image(tmp_path):
    """A rendered receipt whose total is deliberately NOT the last number."""
    font = _receipt_font()

    def _make(lines, name="receipt.png", width=560):
        line_height = 42 if font else 28
        height = 40 + line_height * len(lines)
        img = Image.new("RGB", (width, height), "white")
        draw = ImageDraw.Draw(img)
        y = 20
        for line in lines:
            draw.text((24, y), line, font=font, fill="black")
            y += line_height
        path = tmp_path / name
        img.save(path)
        return path

    return _make


@pytest.fixture
def blank_image(tmp_path):
    path = tmp_path / "blank.png"
    Image.new("RGB", (400, 300), "white").save(path)
    return path


def tesseract_missing():
    """True when Tesseract is absent, so OCR tests can skip cleanly."""
    return not ocr.is_available()
