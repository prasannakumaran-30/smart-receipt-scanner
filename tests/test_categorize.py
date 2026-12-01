"""Expense categorization rules."""
import pytest

from categorize import DEFAULT_CATEGORY, categorize, score_categories


@pytest.mark.parametrize("text,expected", [
    ("Dominos Pizza 450", "Food"),
    ("Reliance Mart Grocery 450", "Groceries"),
    ("UBER TRIP 230", "Travel"),
    ("PVR Cinemas movie ticket", "Entertainment"),
    ("Apollo Pharmacy medicine", "Health"),
    ("Airtel recharge 299", "Utilities"),
    ("Myntra fashion order", "Shopping"),
])
def test_known_merchants_map_to_categories(text, expected):
    assert categorize(text) == expected


def test_substring_false_positive_is_not_groceries():
    """"mart" is a substring of "smart" -- word boundaries must prevent this."""
    assert categorize("SMART TV PURCHASE") != "Groceries"


def test_smartphone_does_not_match_mart():
    assert categorize("smartphone case") == DEFAULT_CATEGORY


def test_unmatched_text_is_others():
    assert categorize("random text 123") == DEFAULT_CATEGORY


@pytest.mark.parametrize("text", ["", None])
def test_empty_text_is_others(text):
    assert categorize(text) == DEFAULT_CATEGORY


def test_matching_is_case_insensitive():
    assert categorize("dominos PIZZA") == categorize("DOMINOS pizza") == "Food"


def test_strongest_category_wins_on_multiple_hits():
    # Two grocery hits against one food hit.
    text = "grocery vegetables and one coffee"
    scores = score_categories(text)
    assert scores["Groceries"] > scores["Food"]
    assert categorize(text) == "Groceries"
