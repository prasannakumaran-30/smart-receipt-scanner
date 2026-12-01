"""Phase 2: score parser variants against SROIE ground truth.

Usage: python -I score.py <cache.json> [--show-failures N]
"""
import json
import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))
from extract import extract_amount_details  # noqa: E402


def truth_to_float(raw):
    """SROIE totals are strings like "9.00", sometimes "RM 9.00" or "1,234.50"."""
    cleaned = re.sub(r"[^\d.]", "", str(raw).replace(",", ""))
    # Collapse accidental double dots.
    if cleaned.count(".") > 1:
        head, _, tail = cleaned.rpartition(".")
        cleaned = head.replace(".", "") + "." + tail
    try:
        return round(float(cleaned), 2)
    except ValueError:
        return None


def old_parser(text):
    """The original implementation: last token matching \\d+\\.\\d{2}."""
    matches = re.findall(r"\d+\.\d{2}", text)
    return round(float(matches[-1]), 2) if matches else None


def new_parser(text):
    amount = extract_amount_details(text)["amount"]
    return round(amount, 2) if amount is not None else None


def main():
    cache_path = sys.argv[1]
    show = 0
    if "--show-failures" in sys.argv:
        show = int(sys.argv[sys.argv.index("--show-failures") + 1])

    with open(cache_path, encoding="utf-8") as fh:
        cache = json.load(fh)

    truth, ocr = cache["truth"], cache["ocr"]
    parsers = {"old (last decimal)": old_parser, "new (labelled total)": new_parser}

    stats = {name: {"hit": 0, "miss": 0, "none": 0, "fails": []} for name in parsers}
    unparseable_truth = 0
    total = 0

    for stem, gt_raw in truth.items():
        gt = truth_to_float(gt_raw)
        if gt is None:
            unparseable_truth += 1
            continue
        text = ocr.get(stem, "")
        total += 1
        for name, fn in parsers.items():
            got = fn(text)
            s = stats[name]
            if got is None:
                s["none"] += 1
                s["fails"].append((stem, gt_raw, None))
            elif abs(got - gt) < 0.005:
                s["hit"] += 1
            else:
                s["miss"] += 1
                s["fails"].append((stem, gt_raw, got))

    print(f"cache: {cache_path}  psm={cache['psm']}")
    print(f"receipts scored: {total}" +
          (f"  (skipped {unparseable_truth} unparseable ground truths)"
           if unparseable_truth else ""))
    print()
    print(f"{'parser':24} {'exact':>7} {'acc':>8} {'wrong':>7} {'no amount':>10}")
    print("-" * 60)
    for name in parsers:
        s = stats[name]
        acc = 100.0 * s["hit"] / total if total else 0.0
        print(f"{name:24} {s['hit']:>7} {acc:>7.1f}% {s['miss']:>7} {s['none']:>10}")

    if show:
        print()
        for name in parsers:
            print(f"--- {name}: first {show} failures (id, truth, got) ---")
            for stem, gt, got in stats[name]["fails"][:show]:
                print(f"    {stem}  truth={gt!r:12} got={got}")
            print()


if __name__ == "__main__":
    main()
