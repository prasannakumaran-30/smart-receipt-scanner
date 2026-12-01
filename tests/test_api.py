"""HTTP API behaviour.

The four cases documented in docs/Testing.md are covered here by the tests
marked "Testing.md case N", so the document's claims are backed by real runs.
"""
import io

import pytest

import ocr
import store
from conftest import tesseract_missing

needs_ocr = pytest.mark.skipif(tesseract_missing(), reason="Tesseract not installed")

RECEIPT_LINES = [
    "GREEN GROCERY MART",
    "Milk 3.49",
    "Bread 2.99",
    "SUBTOTAL 6.48",
    "TAX 0.52",
    "TOTAL 7.00",
    "CASH 10.00",
    "CHANGE 3.00",
]


def test_health_reports_ocr_availability(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.get_json()
    assert body["status"] == "ok"
    assert "ocr_available" in body


# --- Testing.md case 4: no file uploaded -> error response ---------------
def test_missing_file_returns_400(client):
    response = client.post("/ocr", data={})
    assert response.status_code == 400
    assert response.get_json()["error"] == "No image uploaded"


def test_empty_filename_returns_400(client):
    data = {"image": (io.BytesIO(b"x"), "")}
    response = client.post("/ocr", data=data, content_type="multipart/form-data")
    assert response.status_code == 400


def test_disallowed_extension_is_rejected(client):
    data = {"image": (io.BytesIO(b"MZ fake exe"), "payload.exe")}
    response = client.post("/ocr", data=data, content_type="multipart/form-data")
    assert response.status_code == 400
    assert "Unsupported file type" in response.get_json()["error"]


def test_non_image_with_image_extension_is_rejected(client):
    data = {"image": (io.BytesIO(b"this is not a png"), "fake.png")}
    response = client.post("/ocr", data=data, content_type="multipart/form-data")
    assert response.status_code == 400
    assert "not a readable image" in response.get_json()["error"].lower()


def test_oversized_upload_returns_413(client, monkeypatch):
    import config
    monkeypatch.setattr(config, "MAX_UPLOAD_BYTES", 128)
    from app import create_app
    small = create_app()
    small.config.update(TESTING=True)
    with small.test_client() as c:
        data = {"image": (io.BytesIO(b"0" * 5000), "big.png")}
        response = c.post("/ocr", data=data, content_type="multipart/form-data")
    assert response.status_code == 413


def test_ocr_unavailable_returns_503(client, receipt_image, monkeypatch):
    def boom(_path):
        raise ocr.OcrUnavailable("Tesseract is not installed")

    monkeypatch.setattr(ocr, "image_to_text", boom)
    path = receipt_image(RECEIPT_LINES)
    with open(path, "rb") as fh:
        data = {"image": (io.BytesIO(fh.read()), "receipt.png")}
    response = client.post("/ocr", data=data, content_type="multipart/form-data")
    assert response.status_code == 503


def test_uploaded_image_is_not_retained(client, receipt_image, monkeypatch, tmp_path):
    """NFR4: the image must never be left on disk after the request."""
    seen = {}

    def capture(path):
        seen["path"] = path
        assert __import__("os").path.exists(path)
        return "TOTAL 5.00"

    monkeypatch.setattr(ocr, "image_to_text", capture)
    path = receipt_image(RECEIPT_LINES)
    with open(path, "rb") as fh:
        data = {"image": (io.BytesIO(fh.read()), "receipt.png")}
    client.post("/ocr", data=data, content_type="multipart/form-data")

    import os
    assert not os.path.exists(seen["path"])


def test_parsed_receipt_is_recorded_for_analytics(client, receipt_image, monkeypatch):
    monkeypatch.setattr(ocr, "image_to_text", lambda _p: "GROCERY MART\nTOTAL 7.00")
    path = receipt_image(RECEIPT_LINES)
    with open(path, "rb") as fh:
        data = {"image": (io.BytesIO(fh.read()), "receipt.png")}
    response = client.post("/ocr", data=data, content_type="multipart/form-data")

    assert response.get_json()["amount"] == 7.00
    summary = client.get("/analytics").get_json()
    assert summary["count"] == 1
    assert summary["total_sum"] == 7.00


def test_receipt_with_no_amount_is_not_recorded(client, receipt_image, monkeypatch):
    monkeypatch.setattr(ocr, "image_to_text", lambda _p: "THANK YOU")
    path = receipt_image(RECEIPT_LINES)
    with open(path, "rb") as fh:
        data = {"image": (io.BytesIO(fh.read()), "receipt.png")}
    response = client.post("/ocr", data=data, content_type="multipart/form-data")

    assert response.get_json()["amount"] is None
    assert client.get("/analytics").get_json()["count"] == 0


def test_analytics_endpoint_shape(client):
    store.add(10.0, "Food")
    body = client.get("/analytics").get_json()
    assert set(body) == {"count", "total_sum", "by_category"}


def test_receipts_endpoint_lists_records(client):
    store.add(10.0, "Food")
    body = client.get("/receipts").get_json()
    assert len(body["receipts"]) == 1
    assert body["receipts"][0]["category"] == "Food"


def test_serves_frontend_index_at_root(client):
    # The backend serves the frontend directly so one `python app.py` plus
    # one browser tab is enough -- no separate static server needed.
    response = client.get("/")
    assert response.status_code == 200
    assert b"Smart Receipt Scanner" in response.data


def test_serves_frontend_static_assets(client):
    assert client.get("/analytics.html").status_code == 200
    assert client.get("/scan.html").status_code == 200
    assert client.get("/style.css").status_code == 200


# --- Correcting and removing records (OCR is ~61% accurate, so this ------
# --- is the user's way to fix what the parser got wrong) -----------------

def test_patch_updates_amount_and_category(client):
    record = store.add(10.0, "Food")
    response = client.patch(
        f"/receipts/{record['id']}",
        json={"amount": 12.5, "category": "Groceries"},
    )
    assert response.status_code == 200
    body = response.get_json()
    assert body["amount"] == 12.5
    assert body["category"] == "Groceries"


def test_patch_only_updates_fields_provided(client):
    record = store.add(10.0, "Food")
    response = client.patch(f"/receipts/{record['id']}", json={"category": "Travel"})
    body = response.get_json()
    assert body["amount"] == 10.0
    assert body["category"] == "Travel"


def test_patch_rejects_non_numeric_amount(client):
    record = store.add(10.0, "Food")
    response = client.patch(f"/receipts/{record['id']}", json={"amount": "lots"})
    assert response.status_code == 400


def test_patch_rejects_empty_body(client):
    record = store.add(10.0, "Food")
    response = client.patch(f"/receipts/{record['id']}", json={})
    assert response.status_code == 400


def test_patch_unknown_id_returns_404(client):
    response = client.patch("/receipts/does-not-exist", json={"amount": 5})
    assert response.status_code == 404


def test_delete_removes_record(client):
    record = store.add(10.0, "Food")
    response = client.delete(f"/receipts/{record['id']}")
    assert response.status_code == 200
    assert client.get("/receipts").get_json()["receipts"] == []


def test_delete_unknown_id_returns_404(client):
    response = client.delete("/receipts/does-not-exist")
    assert response.status_code == 404


# --- End-to-end tests that really run Tesseract --------------------------

# --- Testing.md case 1: valid receipt -> text + amount + category --------
@needs_ocr
@pytest.mark.ocr
def test_end_to_end_real_ocr_finds_total_not_change(client, receipt_image):
    """The full path: rendered image -> Tesseract -> parse -> categorize."""
    path = receipt_image(RECEIPT_LINES)
    with open(path, "rb") as fh:
        data = {"image": (io.BytesIO(fh.read()), "receipt.png")}
    response = client.post("/ocr", data=data, content_type="multipart/form-data")

    assert response.status_code == 200
    body = response.get_json()
    assert body["raw_text"].strip()
    # The total is 7.00; 3.00 is the change. A naive parser returns 3.00.
    assert body["amount"] == 7.00
    assert body["amount_source"] == "label"


# --- Testing.md case 3: groceries receipt -> Groceries category ----------
@needs_ocr
@pytest.mark.ocr
def test_end_to_end_real_ocr_categorizes_groceries(client, receipt_image):
    path = receipt_image(RECEIPT_LINES)
    with open(path, "rb") as fh:
        data = {"image": (io.BytesIO(fh.read()), "receipt.png")}
    body = client.post("/ocr", data=data, content_type="multipart/form-data").get_json()
    assert body["category"] == "Groceries"


# --- Testing.md case 2: blank image -> no amount found -------------------
@needs_ocr
@pytest.mark.ocr
def test_end_to_end_blank_image_finds_no_amount(client, blank_image):
    with open(blank_image, "rb") as fh:
        data = {"image": (io.BytesIO(fh.read()), "blank.png")}
    response = client.post("/ocr", data=data, content_type="multipart/form-data")

    assert response.status_code == 200
    body = response.get_json()
    assert body["amount"] is None
    assert body["category"] == "Others"


# --- Regression: wide label/amount gaps must not be read column-wise -----
@needs_ocr
@pytest.mark.ocr
def test_wide_column_receipt_still_pairs_label_with_amount(client, receipt_image):
    """Receipts with a wide gap between label and amount.

    Tesseract's default psm 3 reads these COLUMN-wise -- every label first,
    then every amount -- so "TOTAL" and "7.00" land on separate lines and the
    total is missed. config.TESSERACT_PSM defaults to 4 to prevent this.
    """
    wide = [
        "GREEN GROCERY MART",
        "Milk            3.49",
        "Bread           2.99",
        "SUBTOTAL        6.48",
        "TAX             0.52",
        "TOTAL           7.00",
        "CASH           10.00",
        "CHANGE          3.00",
    ]
    path = receipt_image(wide, width=640)
    with open(path, "rb") as fh:
        data = {"image": (io.BytesIO(fh.read()), "wide.png")}
    body = client.post("/ocr", data=data, content_type="multipart/form-data").get_json()

    assert body["amount"] == 7.00, f"got {body['amount']} from: {body['raw_text']!r}"
    assert body["amount_source"] == "label"


def test_default_psm_is_the_benchmarked_choice():
    """psm 6 measured best on SROIE: 55.4%, vs 49.1% psm 4 and 48.2% psm 3."""
    import config
    assert config.TESSERACT_PSM == "6"


def test_health_reports_ocr_configuration():
    """The two settings that move accuracy should be visible at a glance."""
    import config
    from app import create_app
    app = create_app()
    app.config.update(TESTING=True)
    with app.test_client() as c:
        body = c.get("/health").get_json()
    assert body["psm"] == config.TESSERACT_PSM
    assert "tessdata_dir" in body


def test_tessdata_dir_is_passed_to_tesseract(monkeypatch, tmp_path):
    """TESSDATA_DIR must reach Tesseract as --tessdata-dir, or the
    tessdata_best accuracy gain silently does not happen."""
    import config
    import ocr as ocr_mod
    seen = {}

    def fake(img, config=None):          # noqa: A002
        seen["config"] = config
        return "TOTAL 1.00"

    monkeypatch.setattr(config, "TESSDATA_DIR", "/opt/tessdata_best")
    monkeypatch.setattr(ocr_mod.pytesseract, "image_to_string", fake)
    img = tmp_path / "x.png"
    from PIL import Image
    Image.new("RGB", (40, 40), "white").save(img)
    ocr_mod.image_to_text(str(img))
    assert "--tessdata-dir" in seen["config"]
    assert "/opt/tessdata_best" in seen["config"]
