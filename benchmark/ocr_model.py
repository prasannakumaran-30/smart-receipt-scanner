"""OCR SROIE with a chosen tessdata model directory.

Usage: python ocr_model.py <sroie_data> <out.json> <psm> [tessdata_prefix]
"""
import json, os, sys
from concurrent.futures import ProcessPoolExecutor
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))
import pytesseract
from PIL import Image
import config
if config.find_tesseract():
    pytesseract.pytesseract.tesseract_cmd = config.find_tesseract()


def work(a):
    stem, path, psm, prefix = a
    try:
        cfg = f"--psm {psm}"
        if prefix:
            cfg += f' --tessdata-dir "{prefix}"'
        with Image.open(path) as im:
            im.load()
            return stem, pytesseract.image_to_string(im, config=cfg), None
    except Exception as e:
        return stem, "", f"{type(e).__name__}: {e}"


def main():
    d, out, psm = sys.argv[1], sys.argv[2], sys.argv[3]
    prefix = sys.argv[4] if len(sys.argv) > 4 else ""
    jobs, truth = [], {}
    for n in sorted(os.listdir(f"{d}/key")):
        if not n.endswith(".json"): continue
        s = n[:-5]
        k = json.load(open(f"{d}/key/{n}", encoding="utf-8"))
        if "total" not in k: continue
        for e in (".jpg", ".jpeg", ".png"):
            p = f"{d}/img/{s}{e}"
            if os.path.exists(p):
                truth[s] = k["total"]; jobs.append((s, p, psm, prefix)); break
    res, errs = {}, 0
    with ProcessPoolExecutor(max_workers=os.cpu_count()) as pool:
        for s, t, err in pool.map(work, jobs):
            res[s] = t; errs += bool(err)
    json.dump({"psm": psm, "variant": f"tessdata={prefix or 'default'}",
               "truth": truth, "ocr": res}, open(out, "w", encoding="utf-8"))
    print(f"cached={len(res)} errors={errs} -> {out}")


if __name__ == "__main__":
    main()
