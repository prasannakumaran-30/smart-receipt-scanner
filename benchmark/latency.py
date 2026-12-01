"""Time all three OCR engines on the same receipt sample, sequentially, with
nothing else running. Reports median/mean/p90 seconds per receipt and peak RSS.

Usage: python latency.py <sroie_data> <n> [tessdata_best_dir]
"""
import json, os, random, resource, statistics as st, subprocess, sys, time, warnings
warnings.filterwarnings("ignore")

D, N = sys.argv[1], int(sys.argv[2])
BEST = sys.argv[3] if len(sys.argv) > 3 else ""
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))
import config
TESS = config.find_tesseract() or "tesseract"
stems = sorted(f[:-4] for f in os.listdir(f"{D}/img") if f.endswith(".jpg"))
random.seed(7); sample = random.sample(stems, N)
paths = [f"{D}/img/{s}.jpg" for s in sample]

def summarise(name, times, rss_mb):
    times = sorted(times)
    p90 = times[int(0.9 * (len(times) - 1))]
    print(f"{name:22} median {st.median(times):5.2f}s  mean {st.mean(times):5.2f}s  "
          f"p90 {p90:5.2f}s  peak RSS {rss_mb:6.0f} MB", flush=True)
    return {"median": st.median(times), "mean": st.mean(times), "p90": p90, "rss_mb": rss_mb}

def tesseract_run(tessdir):
    # Time the real subprocess, as the app runs it. Peak memory comes from the
    # kernel's accounting of finished children (largest RSS of any child).
    times = []
    for p in paths:
        cmd = [TESS, p, "stdout", "--psm", "6"]
        if tessdir:
            cmd += ["--tessdata-dir", tessdir]
        t = time.time()
        subprocess.run(cmd, capture_output=True, text=True)
        times.append(time.time() - t)
    peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024
    return times, peak


out = {}
t, m = tesseract_run(None)
out["tesseract_fast"] = summarise("Tesseract fast", t, m)
if BEST:
    t, m = tesseract_run(BEST)
    out["tesseract_best"] = summarise("Tesseract best", t, m)

import torch; torch.set_num_threads(os.cpu_count() or 2)
import easyocr
t0 = time.time(); reader = easyocr.Reader(["en"], gpu=False, verbose=False); load = time.time() - t0
times = []
for p in paths:
    t = time.time(); reader.readtext(p); times.append(time.time() - t)
rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024
out["easyocr"] = summarise("EasyOCR (CPU)", times, rss)
out["easyocr"]["model_load_s"] = load
print(f"EasyOCR one-off model load: {load:.1f}s")
json.dump(out, open("latency.json", "w"), indent=1)
