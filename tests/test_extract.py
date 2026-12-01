"""Total-amount detection."""
import pytest

from extract import extract_amount, extract_amount_details, find_amounts


def test_total_wins_over_change_and_cash():
    """The regression that motivated this module: CHANGE is not the total."""
    text = "SUBTOTAL 6.48\nTAX 0.52\nTOTAL 7.00\nCASH 10.00\nCHANGE 3.00"
    assert extract_amount(text) == 7.00


def test_grand_total_outranks_plain_total():
    assert extract_amount("TOTAL 50.00\nGRAND TOTAL 55.00") == 55.00


def test_total_outranks_subtotal_when_both_present():
    """SUBTOTAL must lose to TOTAL, but is not disqualified outright.

    The first version returned None for a receipt whose only total-like line
    was a subtotal. The SROIE benchmark showed that is wrong: when a receipt
    has no separate total line, the subtotal IS the total, and the dataset
    annotates it that way (e.g. receipts 011 and 074). Subtotal is now a
    penalty rather than a veto, which is worth several points of accuracy.
    """
    assert extract_amount("SUBTOTAL 6.48\nTOTAL 7.00") == 7.00
    # Alone, it is the best available answer rather than no answer.
    assert extract_amount("SUBTOTAL 6.48") == 6.48


@pytest.mark.parametrize("line,expected", [
    ("TOTAL $1,234.56", 1234.56),
    ("Amount Due: Rs. 1,23,456.78", 123456.78),
    ("Total ₹499.00", 499.00),
    ("TOTAL 700", 700.0),
    ("Balance Due 88.50", 88.50),
    ("Amount Payable 12.5", 12.5),
])
def test_currency_and_grouping_formats(line, expected):
    assert extract_amount(line) == expected


def test_falls_back_to_largest_decimal_when_unlabelled():
    text = "Milk 3.49\nBread 2.99\n9.99"
    details = extract_amount_details(text)
    assert details["amount"] == 9.99
    assert details["method"] == "largest"


def test_tax_lines_excluded_from_fallback():
    assert extract_amount("TAX 900.00\nMilk 3.49") == 3.49


@pytest.mark.parametrize("text", ["", "   \n  \n", None, "THANK YOU FOR SHOPPING"])
def test_no_amount_returns_none(text):
    assert extract_amount(text) is None


def test_details_report_source_line_for_labelled_total():
    details = extract_amount_details("ITEMS 2\nTOTAL 42.00")
    assert details["method"] == "label"
    assert "42.00" in details["line"]


def test_find_amounts_returns_reading_order():
    assert find_amounts("1.00 then 2.00 then 3.00") == [1.0, 2.0, 3.0]


def test_zero_and_negative_are_rejected():
    assert find_amounts("0.00") == []
    assert extract_amount("TOTAL 0.00") is None


# --- OCR decimal-point repair ---------------------------------------------
@pytest.mark.parametrize("line,expected", [
    ("TOTAL RM 14-10", 14.10),      # hyphen read in place of the point
    ("Nett Total: #7,60", 7.60),    # comma read in place of the point
    ("Total (RM) 8,00", 8.00),
])
def test_ocr_decimal_misreads_are_repaired(line, expected):
    """OCR often reads the decimal point as ',' or '-'. A separator followed by
    exactly two final digits cannot be a thousands group, so it is a point."""
    assert extract_amount(line) == expected


@pytest.mark.parametrize("line,expected", [
    ("TOTAL $1,234.56", 1234.56),
    ("Amount Due: Rs. 1,23,456.78", 123456.78),
    ("TOTAL 1,234", 1234.0),        # three-digit group really is thousands
])
def test_real_thousands_separators_are_untouched(line, expected):
    assert extract_amount(line) == expected


def test_dates_do_not_become_amounts():
    """'25-12-2018' must not be repaired into a phantom 25.12."""
    assert 25.12 not in find_amounts("Date: 25-12-2018 10:30")


# --- Tax word order -------------------------------------------------------
def test_tax_line_mentioning_total_does_not_beat_the_total():
    """'GST INCLUDED IN TOTAL' is about the tax; 'TOTAL INCL. GST' is about
    the total. Word order decides, not merely whether both words appear."""
    text = "GST @6% INCLUDED IN TOTAL RM 1.97\nTOTAL INCL. GST@6% RM 34.80"
    assert extract_amount(text) == 34.80


def test_total_qualified_by_tax_is_still_the_total():
    assert extract_amount("TOTAL INCL GST 15.90") == 15.90
