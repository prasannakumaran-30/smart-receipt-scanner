"""Phase 1: OCR every SROIE receipt once and cache the text.

OCR dominates the runtime, so we pay it once and write the results to a JSON
cache. Parser variants are then scored against the cache in seconds, which
makes iterating on the parser practical.

Usage: python -I ocr_cache.py <sroie_data_dir> <out.json> [psm]
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

BACKEND = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend")
sys.path.insert(0, BACKEND)

import pytesseract                      # noqa: E402
from PIL import Image                   # noqa: E402

import config
if config.find_tesseract():
    pytesseract.pytesseract.tesseract_cmd = config.find_tesseract()


def ocr_one(args):
    stem, img_path, psm = args
    try:
        with Image.open(img_path) as img:
            img.load()
            text = pytesseract.image_to_string(img, config=f"--psm {psm}")
        return stem, text, None
    except Exception as exc:                      # noqa: BLE001
        return stem, "", f"{type(exc).__name__}: {exc}"


def main():
    data_dir, out_path = sys.argv[1], sys.argv[2]
    psm = sys.argv[3] if len(sys.argv) > 3 else "4"

    img_dir = os.path.join(data_dir, "img")
    key_dir = os.path.join(data_dir, "key")

    jobs = []
    truth = {}
    for name in sorted(os.listdir(key_dir)):
        if not name.endswith(".json"):
            continue
        stem = name[:-5]
        with open(os.path.join(key_dir, name), encoding="utf-8") as fh:
            key = json.load(fh)
        if "total" not in key:
            continue
        img = None
        for ext in (".jpg", ".jpeg", ".png"):
            candidate = os.path.join(img_dir, stem + ext)
            if os.path.exists(candidate):
                img = candidate
                break
        if img is None:
            continue
        truth[stem] = key["total"]
        jobs.append((stem, img, psm))

    print(f"receipts with ground-truth total: {len(jobs)} | psm={psm}", flush=True)

    results = {}
    errors = 0
    with ProcessPoolExecutor(max_workers=os.cpu_count()) as pool:
        for i, (stem, text, err) in enumerate(pool.map(ocr_one, jobs), 1):
            results[stem] = text
            if err:
                errors += 1
            if i % 100 == 0:
                print(f"  {i}/{len(jobs)}", flush=True)

    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"psm": psm, "truth": truth, "ocr": results}, fh)

    print(f"done: {len(results)} cached, {errors} OCR errors -> {out_path}")


if __name__ == "__main__":
    main()
