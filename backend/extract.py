"""Total-amount detection from OCR'd receipt text.

Design is driven by measurement against the SROIE receipt benchmark (626 real
annotated receipts), not intuition. Two lessons from that data shaped it:

1. Taking the last money-like number is badly wrong. On a receipt ending
   "TOTAL 7.00 / CASH 10.00 / CHANGE 3.00" it returns the change. Measured at
   13-16% exact-match on SROIE.

2. Hard-excluding lines that mention tax is worse than wrong -- it is an own
   goal. Real receipts label the total as "TOTAL INCL. GST@6% RM 15.90" or
   "Total Sales Incl GST 5.90". Blacklisting "gst" threw away the correct
   line on 125 of 371 failures in the first version.

So instead of hard include/exclude lists, every line carrying a money value is
scored. A tax or subtotal word is a penalty, not a veto, and it is discounted
when the line also carries a genuine total label. The best-scoring line wins;
only when no line carries any total label at all do we fall back to a
heuristic.
"""
import re

# Strong total labels (tier 1) and ordinary ones (tier 2).
STRONG_LABELS = (
    "grand total", "amount due", "balance due", "amount payable",
    "net payable", "total due", "total payable", "amount to pay",
    "net total", "total amount", "total sales", "total inclusive",
)
WEAK_LABELS = ("total", "net amount", "amount paid", "amount", "paid", "due")

# Words that make a line *less* likely to be the total. These are penalties,
# never vetoes -- see the module docstring.
SUBTOTAL_RE = re.compile(r"\bsub[\s\-]?total\b", re.IGNORECASE)
CHANGE_RE = re.compile(r"\bchange\b", re.IGNORECASE)
TENDER_RE = re.compile(r"\b(cash|tendered|tender|card|upi|visa|master)\b", re.IGNORECASE)
TAX_RE = re.compile(r"\b(gst|sst|vat|tax|cgst|sgst|igst|service\s*charge)\b", re.IGNORECASE)
ROUND_RE = re.compile(r"\b(round(ing)?(\s*off)?|adjustment|discount|savings?|voucher)\b",
                      re.IGNORECASE)
# "incl GST", "inclusive of GST", "with GST" -- marks tax as a qualifier on a
# total rather than the subject of the line.
TAX_QUALIFIER_RE = re.compile(
    r"\b(incl?|inclusive|including|include[sd]?|with|after|inc)\b", re.IGNORECASE
)
QTY_RE = re.compile(r"\b(qty|quantity|item|items|pcs|unit)\b", re.IGNORECASE)

_MONEY = re.compile(
    r"(?<![\d.])"
    r"(?:(?:rm|rs|inr|usd|eur|gbp)\.?\s*|[₹$€£]\s*)?"
    r"(\d{1,3}(?:[,  ]\d{2,3})+(?:\.\d{1,2})?|\d+(?:\.\d{1,2})?)"
    r"(?![\d])",
    re.IGNORECASE,
)


def _to_float(token):
    cleaned = token.replace(",", "").replace(" ", "").replace(" ", "")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return value if value > 0 else None


# OCR engines often misread the decimal point as a comma or hyphen:
# "7,56", "#7,60", "14-10". A comma or hyphen followed by exactly two final
# digits cannot be a thousands group -- those are three digits, and Indian
# grouping (1,23,456) also ends in three -- so it must be a decimal point.
# Sequences that continue with another separator are left alone, so dates
# ("25-12-2018") and phone numbers do not turn into phantom amounts.
_DECIMAL_COMMA = re.compile(r"(?<![\d,\-/])(\d{1,6})[,\-](\d{2})(?![\d,.\-/])")


def _repair_decimals(text):
    return _DECIMAL_COMMA.sub(r"\1.\2", text)


def find_amounts(text):
    """Every money-like value in the text, in reading order."""
    if not text:
        return []
    text = _repair_decimals(text)
    out = []
    for match in _MONEY.finditer(text):
        value = _to_float(match.group(1))
        if value is not None:
            out.append(value)
    return out


def _label_score(line):
    """How strongly this line claims to be the total. None = no claim at all."""
    low = line.lower()
    score = None

    if any(label in low for label in STRONG_LABELS):
        score = 100.0
    elif any(re.search(r"\b" + re.escape(w) + r"\b", low) for w in WEAK_LABELS):
        score = 60.0

    has_label = score is not None
    if not has_label:
        score = 0.0

    # Penalties. A tax word on a line that also has a total label is a
    # qualifier ("TOTAL INCL GST"), so it barely counts against it.
    if SUBTOTAL_RE.search(line):
        score -= 45.0
    if CHANGE_RE.search(line):
        score -= 95.0
    if TENDER_RE.search(line):
        score -= 70.0
    if ROUND_RE.search(line):
        # Softening this for labelled lines was measured and made things
        # worse (-0.5pp), so rounding/discount lines stay heavily penalised
        # whether or not they also say "total".
        score -= 50.0
    tax = TAX_RE.search(line)
    if tax:
        qualified = bool(TAX_QUALIFIER_RE.search(line))
        # Word order decides what the line is about. "TOTAL INCL. GST 15.90"
        # is a total qualified by tax; "GST @6% INCLUDED IN TOTAL 1.97" is a
        # tax line that mentions the total. Only the first gets the discount.
        total_pos = low.find("total")
        tax_first = total_pos == -1 or tax.start() < total_pos
        if has_label and qualified and not tax_first:
            score -= 5.0
        elif has_label and not tax_first:
            score -= 25.0
        else:
            score -= 60.0
    if QTY_RE.search(line):
        score -= 20.0

    return score if has_label else None


def extract_amount_details(text):
    """Best guess at the receipt total.

    Returns {amount, method, line}. method is "label" when a line claiming to
    be the total was chosen, "largest" for the no-label fallback, None when
    nothing credible was found.
    """
    nothing = {"amount": None, "method": None, "line": None}
    if not text or not text.strip():
        return nothing

    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not lines:
        return nothing

    best = None  # (score, index, amount, line)
    for index, line in enumerate(lines):
        label = _label_score(line)
        if label is None:
            continue
        amounts = find_amounts(line)
        if not amounts:
            continue
        # Totals sit near the bottom of a receipt; break ties that way.
        score = label + 6.0 * (index / len(lines))
        # A total is a currency value, so prefer tokens with two decimal
        # places over bare integers -- OCR often merges a quantity or a
        # column fragment onto the same line ("Total 75.00 450:", and
        # "Total Item(s) : 1" when OCR mangles the word "Item").
        # Measured on SROIE: taking the LAST value on the line beats taking
        # the largest (55.4% vs 53.1% exact match), because the amount follows
        # its label. A line carrying a value with real decimal places is more
        # likely to be the total than one carrying only integers, so it gets a
        # small bonus -- worth +0.7pp.
        precise = [v for v in amounts if round(v, 2) != round(v, 0)]
        picked = amounts[-1]
        if precise:
            score += 4.0
        candidate = (score, index, picked, line)
        if best is None or candidate[0] > best[0]:
            best = candidate

    if best is not None:
        return {"amount": best[2], "method": "label", "line": best[3]}

    # No line claimed to be a total. Fall back to the largest decimal value,
    # which beats "the last one" by a wide margin, skipping obvious non-totals.
    pool = []
    for line in lines:
        if CHANGE_RE.search(line) or TENDER_RE.search(line) or TAX_RE.search(line):
            continue
        pool.extend(find_amounts(line))
    decimals = [v for v in pool if round(v, 2) != round(v, 0)]
    chosen = decimals or pool
    if chosen:
        return {"amount": max(chosen), "method": "largest", "line": None}

    return nothing


def extract_amount(text):
    """Convenience wrapper returning just the float (or None)."""
    return extract_amount_details(text)["amount"]
