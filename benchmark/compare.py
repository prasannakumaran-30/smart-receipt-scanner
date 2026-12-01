"""Paired comparison of OCR/preprocessing variants against a baseline.

Accuracy differences on 625 receipts are easy to over-read: one standard
error is about 2 percentage points, so a 1-2pp gap is noise. Because every
variant is scored on the SAME receipts, a paired test (McNemar) is far more
sensitive than comparing two independent proportions -- it looks only at the
receipts where the two pipelines disagree.

Usage: python -I compare.py <baseline.json> <variant.json> [...]
"""
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))
from extract import extract_amount_details  # noqa: E402


def truth_to_float(raw):
    cleaned = re.sub(r"[^\d.]", "", str(raw).replace(",", ""))
    if cleaned.count(".") > 1:
        head, _, tail = cleaned.rpartition(".")
        cleaned = head.replace(".", "") + "." + tail
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def correctness(cache):
    """{stem: True/False} for whether the parser got this receipt right."""
    out = {}
    for stem, raw in cache["truth"].items():
        gt = truth_to_float(raw)
        if gt is None:
            continue
        got = extract_amount_details(cache["ocr"].get(stem, ""))["amount"]
        out[stem] = got is not None and abs(round(got, 2) - gt) < 0.005
    return out


def binom_two_sided(b, c):
    """Exact two-sided binomial p-value for McNemar with n = b + c, p = 0.5."""
    n = b + c
    if n == 0:
        return 1.0
    k = max(b, c)
    tail = sum(math.comb(n, i) for i in range(k, n + 1)) / (2 ** n)
    return min(1.0, 2 * tail)


def main():
    base_path, variants = sys.argv[1], sys.argv[2:]
    base = correctness(json.load(open(base_path, encoding="utf-8")))
    n = len(base)
    base_acc = 100.0 * sum(base.values()) / n
    se = 100.0 * math.sqrt((base_acc / 100) * (1 - base_acc / 100) / n)

    print(f"baseline: {os.path.basename(base_path)}  {base_acc:.1f}%  "
          f"(n={n}, 1 SE = {se:.1f}pp)")
    print()
    print(f"{'variant':24} {'acc':>7} {'delta':>8} {'fixed':>6} {'broke':>6} {'p':>8}  verdict")
    print("-" * 78)

    for path in variants:
        var = correctness(json.load(open(path, encoding="utf-8")))
        shared = [s for s in base if s in var]
        acc = 100.0 * sum(var[s] for s in shared) / len(shared)
        c = sum(1 for s in shared if not base[s] and var[s])   # variant fixed
        b = sum(1 for s in shared if base[s] and not var[s])   # variant broke
        p = binom_two_sided(b, c)
        delta = acc - base_acc
        if p >= 0.05:
            verdict = "no real difference"
        elif delta > 0:
            verdict = "BETTER"
        else:
            verdict = "worse"
        name = os.path.basename(path).replace("prep_", "").replace(".json", "")
        print(f"{name:24} {acc:>6.1f}% {delta:>+7.1f}pp {c:>6} {b:>6} {p:>8.4f}  {verdict}")


if __name__ == "__main__":
    main()
