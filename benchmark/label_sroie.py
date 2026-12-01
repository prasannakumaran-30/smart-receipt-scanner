"""Turn SROIE line boxes + key.json into word-level BIO labels for LayoutLMv3.

The fiddly part of this whole pipeline. Two traps:

1. box/*.csv is "x1,y1,...,x4,y4,TEXT" and TEXT itself contains commas
   ("NO.53 55,57 & 59, JALAN SAGU 18,"). Splitting on every comma shreds it.
   Split on the FIRST 8 only.
2. The dataset gives line-level boxes but LayoutLMv3 wants one box per word,
   so each line is split on whitespace and its box divided proportionally by
   character offset.
"""
import csv
import json
import os
import re

LABELS = ["O",
          "B-COMPANY", "I-COMPANY",
          "B-DATE", "I-DATE",
          "B-ADDRESS", "I-ADDRESS",
          "B-TOTAL", "I-TOTAL"]
LABEL2ID = {l: i for i, l in enumerate(LABELS)}


def read_boxes(path):
    """[(text, [x0,y0,x1,y1]), ...] in file order."""
    out = []
    with open(path, encoding="utf-8", errors="ignore") as fh:
        for raw in fh:
            raw = raw.rstrip("\n").rstrip("\r")
            if not raw.strip():
                continue
            parts = raw.split(",", 8)
            if len(parts) < 9:
                continue
            try:
                coords = [int(float(p)) for p in parts[:8]]
            except ValueError:
                continue
            text = parts[8].strip()
            if not text:
                continue
            xs, ys = coords[0::2], coords[1::2]
            out.append((text, [min(xs), min(ys), max(xs), max(ys)]))
    return out


def group_into_rows(lines):
    """Sort boxes into true reading order and group them into visual rows.

    Two problems with using file order: box/*.csv is not reliably in reading
    order (receipt 000 has its TOTAL line appended last), and a label and its
    amount are usually SEPARATE boxes in different columns on the same row
    ("TOTAL:" at x=245, "9.00" at x=412, both at y=639). Grouping by vertical
    overlap puts them back together, which is what makes it possible to tell
    whether an amount sits on a line labelled as the total.
    """
    if not lines:
        return []
    heights = sorted(max(1, b[3] - b[1]) for _, b in lines)
    tol = max(6, int(0.6 * heights[len(heights) // 2]))

    ordered = sorted(lines, key=lambda tb: ((tb[1][1] + tb[1][3]) / 2, tb[1][0]))
    rows, current, anchor = [], [], None
    for text, box in ordered:
        centre = (box[1] + box[3]) / 2
        if anchor is None or abs(centre - anchor) <= tol:
            current.append((text, box))
            anchor = centre if anchor is None else anchor
        else:
            rows.append(sorted(current, key=lambda tb: tb[1][0]))
            current, anchor = [(text, box)], centre
    if current:
        rows.append(sorted(current, key=lambda tb: tb[1][0]))
    return rows


def words_with_boxes(lines):
    """Split each line into words, dividing its box proportionally.

    Also returns a line index per word, needed to tell whether a candidate
    amount sits on a line that is actually labelled as the total.
    """
    words, boxes, line_ids = [], [], []
    flat = []
    for row_no, row in enumerate(group_into_rows(lines)):
        for text, box in row:
            flat.append((row_no, text, box))
    for line_no, text, (x0, y0, x1, y1) in flat:
        toks = text.split()
        if not toks:
            continue
        span = max(1, len(text))
        width = max(1, x1 - x0)
        cursor = 0
        for tok in toks:
            start = text.find(tok, cursor)
            if start < 0:
                start = cursor
            end = start + len(tok)
            cursor = end
            wx0 = x0 + int(width * start / span)
            wx1 = x0 + int(width * end / span)
            words.append(tok)
            boxes.append([wx0, y0, max(wx0 + 1, wx1), y1])
            line_ids.append(line_no)
    return words, boxes, line_ids


def _norm(s):
    return re.sub(r"[^0-9a-z]", "", str(s).lower())


def _norm_money(s):
    return re.sub(r"[^0-9.]", "", str(s).replace(",", ""))


def _tag_span(labels, start, length, entity):
    for k in range(start, start + length):
        labels[k] = LABEL2ID[("B-" if k == start else "I-") + entity]


TOTAL_CUE = re.compile(r"total|amount|due|payable|nett?$", re.IGNORECASE)
TOTAL_ANTICUE = re.compile(r"sub|change|cash|tender|saving|discount|round",
                           re.IGNORECASE)


def _find_total(words, target, line_ids=None):
    """Index of the word holding the total value.

    A receipt prints its total several times -- subtotal, total, cash
    tendered, and sometimes in the footer. Taking the last occurrence tags
    whichever came last, which on some receipts is a stray figure under
    "PLEASE COME AGAIN". That is label noise: the value is right but the
    position teaches the model the wrong cue. So prefer an occurrence whose
    own line carries a total keyword and no disqualifying one.
    """
    want = _norm_money(target)
    if not want:
        return None
    hits = [i for i, w in enumerate(words) if _norm_money(w) == want]
    if not hits:
        # the amount may be glued to a currency marker, e.g. "RM9.00"
        hits = [i for i, w in enumerate(words)
                if want and _norm_money(w).endswith(want)]
    if not hits:
        return None
    if line_ids is None:
        return hits[-1]

    by_line = {}
    for i, ln in enumerate(line_ids):
        by_line.setdefault(ln, []).append(words[i])

    best, best_rank = None, -1
    for i in hits:
        line_text = " ".join(by_line.get(line_ids[i], []))
        cue = bool(TOTAL_CUE.search(line_text))
        anti = bool(TOTAL_ANTICUE.search(line_text))
        rank = 2 if (cue and not anti) else (1 if cue else 0)
        # later occurrences win ties, as totals sit low on the receipt
        if rank >= best_rank:
            best_rank, best = rank, i
    return best


def _find_sequence(words, target, min_ratio=0.6):
    """Best contiguous window of words matching a multi-word entity."""
    tgt = [_norm(t) for t in str(target).split() if _norm(t)]
    if not tgt:
        return None
    norm_words = [_norm(w) for w in words]
    n = len(tgt)
    best, best_score = None, 0.0
    for size in (n, max(1, n - 1), n + 1):
        for i in range(0, max(1, len(words) - size + 1)):
            window = norm_words[i:i + size]
            if not window:
                continue
            matched = sum(1 for t in tgt if t in window)
            score = matched / n
            if score > best_score:
                best_score, best = score, (i, size)
    return best if best_score >= min_ratio else None


def label_receipt(box_path, key_path):
    lines = read_boxes(box_path)
    words, boxes, line_ids = words_with_boxes(lines)
    if not words:
        return None
    with open(key_path, encoding="utf-8") as fh:
        key = json.load(fh)

    labels = [LABEL2ID["O"]] * len(words)
    found = {}

    for entity, field in (("COMPANY", "company"), ("ADDRESS", "address"), ("DATE", "date")):
        value = key.get(field)
        if not value:
            continue
        span = _find_sequence(words, value)
        if span:
            _tag_span(labels, span[0], span[1], entity)
            found[entity] = True

    if key.get("total"):
        idx = _find_total(words, key["total"], line_ids)
        if idx is not None:
            _tag_span(labels, idx, 1, "TOTAL")
            found["TOTAL"] = True

    return {"words": words, "boxes": boxes, "labels": labels,
            "key": key, "found": found}
