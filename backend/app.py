"""Smart Receipt Scanner -- Flask API.

Routes:
    GET  /health     service + OCR availability
    POST /ocr        upload a receipt image, get amount + category
    GET  /analytics  totals across everything processed so far
    GET  /receipts   the stored records themselves
"""
import os
import tempfile

from flask import Flask, jsonify, request
from flask_cors import CORS

import categorize
import config
import extract
import ocr
import store


def _allowed(filename):
    return os.path.splitext(filename or "")[1].lower() in config.ALLOWED_EXTENSIONS


def create_app():
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = config.MAX_UPLOAD_BYTES

    origins = (
        "*" if config.CORS_ORIGINS.strip() == "*"
        else [o.strip() for o in config.CORS_ORIGINS.split(",") if o.strip()]
    )
    CORS(app, resources={r"/*": {"origins": origins}})

    ocr.configure()

    @app.get("/health")
    def health():
        return jsonify({
            "status": "ok",
            "ocr_available": ocr.is_available(),
            "tesseract_path": config.find_tesseract(),
            "tessdata_dir": config.TESSDATA_DIR or None,
            "psm": config.TESSERACT_PSM,
        })

    @app.post("/ocr")
    def scan():
        if "image" not in request.files:
            return jsonify({"error": "No image uploaded"}), 400

        upload = request.files["image"]
        if not upload.filename:
            return jsonify({"error": "No image uploaded"}), 400
        if not _allowed(upload.filename):
            return jsonify({
                "error": "Unsupported file type",
                "allowed": sorted(config.ALLOWED_EXTENSIONS),
            }), 400

        # A fixed temp.jpg in the working directory let concurrent requests
        # overwrite each other's images. Use a unique path per request, and
        # delete it in a finally block so NFR4 (never keep the image) holds
        # even when OCR raises.
        suffix = os.path.splitext(upload.filename)[1].lower()
        handle, tmp_path = tempfile.mkstemp(prefix="receipt-", suffix=suffix)
        os.close(handle)

        try:
            upload.save(tmp_path)
            text = ocr.image_to_text(tmp_path)
        except ocr.InvalidImage:
            return jsonify({"error": "Uploaded file is not a readable image"}), 400
        except ocr.OcrUnavailable as exc:
            return jsonify({"error": str(exc)}), 503
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

        details = extract.extract_amount_details(text)
        category = categorize.categorize(text)
        amount = details["amount"]

        if amount is not None:
            store.add(amount, category, filename=upload.filename)

        return jsonify({
            "raw_text": text,
            "amount": amount,
            "amount_source": details["method"],
            "category": category,
        })

    @app.get("/analytics")
    def analytics():
        return jsonify(store.summary())

    @app.get("/receipts")
    def receipts():
        return jsonify({"receipts": store.load()})

    @app.errorhandler(413)
    def too_large(_exc):
        limit_mb = round(config.MAX_UPLOAD_BYTES / (1024 * 1024), 1)
        return jsonify({"error": f"Image too large (limit {limit_mb} MB)"}), 413

    return app


app = create_app()

if __name__ == "__main__":
    # debug follows FLASK_DEBUG so production runs are not stuck in debug mode.
    app.run(
        host=os.environ.get("HOST", "127.0.0.1"),
        port=int(os.environ.get("PORT", 5000)),
        debug=os.environ.get("FLASK_DEBUG", "0") == "1",
    )
