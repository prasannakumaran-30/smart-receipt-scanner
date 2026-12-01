"""OCR SROIE under a preprocessing variant and cache the text.

Usage: python ocr_prep.py <sroie_data> <variant> <out.json> [psm]
"""
import json
import os
import sys
from concurrent.futures import ProcessPoolExecutor

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cv2
import pytesseract
from PIL import Image

import prep

import config
if config.find_tesseract():
    pytesseract.pytesseract.tesseract_cmd = config.find_tesseract()


def work(args):
    stem, path, variant, psm = args
    try:
        img = cv2.imread(path, cv2.IMREAD_COLOR)
        if img is None:
            return stem, "", "unreadable"
        out = prep.VARIANTS[variant](img)
        text = pytesseract.image_to_string(Image.fromarray(out), config=f"--psm {psm}")
        return stem, text, None
    except Exception as exc:                       # noqa: BLE001
        return stem, "", f"{type(exc).__name__}: {exc}"


def main():
    data_dir, variant, out_path = sys.argv[1], sys.argv[2], sys.argv[3]
    psm = sys.argv[4] if len(sys.argv) > 4 else "6"
    img_dir, key_dir = os.path.join(data_dir, "img"), os.path.join(data_dir, "key")

    jobs, truth = [], {}
    for name in sorted(os.listdir(key_dir)):
        if not name.endswith(".json"):
            continue
        stem = name[:-5]
        with open(os.path.join(key_dir, name), encoding="utf-8") as fh:
            key = json.load(fh)
        if "total" not in key:
            continue
        for ext in (".jpg", ".jpeg", ".png"):
            p = os.path.join(img_dir, stem + ext)
            if os.path.exists(p):
                truth[stem] = key["total"]
                jobs.append((stem, p, variant, psm))
                break

    results, errs = {}, 0
    with ProcessPoolExecutor(max_workers=os.cpu_count()) as pool:
        for stem, text, err in pool.map(work, jobs):
            results[stem] = text
            errs += bool(err)

    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump({"psm": psm, "variant": variant, "truth": truth, "ocr": results}, fh)
    print(f"{variant:24} cached={len(results)} errors={errs}")


if __name__ == "__main__":
    main()
