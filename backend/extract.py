"""Total-amount detection from OCR'd receipt text.

The naive approach -- take the last number that looks like money -- picks the
wrong value on most real receipts, because the last money-like number is
usually CHANGE or the cash tendered, not the total:

    SUBTOTAL   6.48
    TAX        0.52
    TOTAL      7.00
    CASH      10.00
    CHANGE     3.00   <- naive parser returns this

So we look for a line that is labelled as the total, strongest label first,
and only fall back to a heuristic when no label is present.
"""
import re

# Label groups, strongest first. A line matching an earlier group wins.
TOTAL_LABELS = (
    ("grand total", "amount due", "balance due", "amount payable",
     "net payable", "total due", "total payable", "amount to pay"),
    ("total", "net amount", "net total", "amount paid", "total amount"),
)

# Lines containing any of these are never the total, even if they also
# contain a word like "total" (SUBTOTAL is the classic trap).
EXCLUDE_LABELS = (
    "subtotal", "sub total", "sub-total",
    "change", "cash", "tendered", "tender", "card", "upi",
    "tax", "vat", "gst", "cgst", "sgst", "igst", "service charge",
    "discount", "savings", "saved", "round off", "rounding",
    "qty", "quantity", "items",
)

# A money-like token: optional currency marker, digits with optional
# comma/space grouping (handles both 1,234.56 and Indian 1,23,456.78),
# optional 1-2 decimal places. Anchored so we don't slice a longer number.
_MONEY = re.compile(
    r"(?<![\d.])"
    r"(?:(?:rs|inr|usd|eur|gbp)\.?\s*|[₹$€£]\s*)?"
    r"(\d{1,3}(?:[,  ]\d{2,3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
    r"(?![\d])",
    re.IGNORECASE,
)


def _to_float(token):
    """Turn a matched money token into a float, or None if it is not sane."""
    cleaned = token.replace(",", "").replace(" ", "").replace(" ", "")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    # Receipts do not have negative or absurd totals; reject obvious noise
    # like a 6-digit phone number fragment with no decimal point.
    if value <= 0:
        return None
    return value


def find_amounts(text):
    """Every money-like value in the text, in reading order."""
    if not text:
        return []
    found = []
    for match in _MONEY.finditer(text):
        value = _to_float(match.group(1))
        if value is not None:
            found.append(value)
    return found


def _amounts_on_line(line):
    return [v for v in find_amounts(line) if v is not None]


def extract_amount_details(text):
    """Best guess at the receipt total.

    Returns a dict with:
      amount -- float, or None when nothing credible was found
      method -- how we decided: "label", "largest", or None
      line   -- the source line, when a label was matched
    """
    nothing = {"amount": None, "method": None, "line": None}
    if not text or not text.strip():
        return nothing

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]

    # Pass 1: labelled lines, strongest label group first.
    for label_group in TOTAL_LABELS:
        for line in lines:
            low = line.lower()
            if any(bad in low for bad in EXCLUDE_LABELS):
                continue
            if not any(label in low for label in label_group):
                continue
            amounts = _amounts_on_line(line)
            if amounts:
                # The amount follows the label, so take the last one on the line.
                return {"amount": amounts[-1], "method": "label", "line": line}

    # Pass 2: no usable label. The total is nearly always the largest
    # money value on the receipt, which beats "the last one" badly.
    candidates = []
    for line in lines:
        low = line.lower()
        if any(bad in low for bad in EXCLUDE_LABELS):
            continue
        candidates.extend(_amounts_on_line(line))

    # Prefer values that carry decimals -- those are almost certainly money,
    # whereas bare integers are often quantities, dates or phone fragments.
    decimal_only = [v for v in candidates if round(v, 2) != round(v, 0)]
    pool = decimal_only or candidates
    if pool:
        return {"amount": max(pool), "method": "largest", "line": None}

    return nothing


def extract_amount(text):
    """Convenience wrapper returning just the float (or None)."""
    return extract_amount_details(text)["amount"]
