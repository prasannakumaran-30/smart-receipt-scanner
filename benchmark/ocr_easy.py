"""OCR SROIE with EasyOCR, regroup its boxes into visual rows, cache text +
per-image latency. Saves progress every 25 images so it can resume.

Usage: python ocr_easy.py <sroie_data> <out.json>
"""
import json, os, sys, time, warnings
warnings.filterwarnings("ignore")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import torch
torch.set_num_threads(os.cpu_count() or 2)
import easyocr
from label_sroie import group_into_rows


def to_rows_text(results):
    """EasyOCR gives (quad, text, conf) boxes in arbitrary order. Group them
    into visual rows so 'TOTAL' and its amount land on one line, as they do
    in Tesseract output -- otherwise the comparison is unfair to EasyOCR."""
    lines = []
    for quad, text, _conf in results:
        xs = [p[0] for p in quad]; ys = [p[1] for p in quad]
        lines.append((text, [int(min(xs)), int(min(ys)), int(max(xs)), int(max(ys))]))
    rows = group_into_rows(lines)
    return "\n".join(" ".join(t for t, _ in row) for row in rows)


def save(out, payload):
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(payload, fh)
    os.replace(tmp, out)


def main():
    d, out = sys.argv[1], sys.argv[2]
    truth, jobs = {}, []
    for n in sorted(os.listdir(f"{d}/key")):
        if not n.endswith(".json"): continue
        s = n[:-5]
        k = json.load(open(f"{d}/key/{n}", encoding="utf-8"))
        if "total" not in k: continue
        for e in (".jpg", ".jpeg", ".png"):
            p = f"{d}/img/{s}{e}"
            if os.path.exists(p):
                truth[s] = k["total"]; jobs.append((s, p)); break

    payload = {"psm": "n/a", "variant": "easyocr", "truth": truth,
               "ocr": {}, "latency": {}}
    if os.path.exists(out):
        payload = json.load(open(out, encoding="utf-8"))
        payload["truth"] = truth
    reader = easyocr.Reader(["en"], gpu=False, verbose=False)

    todo = [(s, p) for s, p in jobs if s not in payload["ocr"]]
    print(f"{len(jobs)} receipts, {len(todo)} to do", flush=True)
    for i, (s, p) in enumerate(todo, 1):
        t = time.time()
        try:
            text = to_rows_text(reader.readtext(p))
        except Exception as exc:                 # noqa: BLE001
            text = ""
            print(f"  {s}: {type(exc).__name__}", flush=True)
        payload["latency"][s] = round(time.time() - t, 3)
        payload["ocr"][s] = text
        if i % 25 == 0 or i == len(todo):
            save(out, payload)
            print(f"  {len(payload['ocr'])}/{len(jobs)}", flush=True)
    print("done", flush=True)


if __name__ == "__main__":
    main()
