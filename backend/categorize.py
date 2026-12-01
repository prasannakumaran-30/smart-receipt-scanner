"""Rule-based expense categorization.

Matching is word-boundary aware on purpose. Plain substring matching -- what
the first version did -- misfires badly: "mart" is a substring of "smart", so
a receipt mentioning a "Smart TV" was filed under Groceries. Multi-word
keywords are matched as phrases.

Whichever category collects the most keyword hits wins; ties break toward the
earlier category in CATEGORY_KEYWORDS.
"""
import re

CATEGORY_KEYWORDS = {
    "Food": [
        "restaurant", "cafe", "coffee", "pizza", "burger", "grill", "diner",
        "bakery", "food", "kitchen", "biryani", "dosa", "swiggy", "zomato",
        "mcdonald", "kfc", "domino", "starbucks", "dhaba", "bar", "pub",
        "canteen", "hotel", "eatery", "juice", "tea", "snack",
    ],
    "Groceries": [
        "grocery", "groceries", "mart", "supermarket", "hypermarket",
        "walmart", "dmart", "bigbasket", "blinkit", "zepto", "reliance fresh",
        "more megastore", "provision", "vegetable", "vegetables", "fruits",
        "dairy", "milk", "bread", "eggs", "rice", "flour", "kirana",
    ],
    "Travel": [
        "uber", "ola", "rapido", "bus", "train", "railway", "irctc", "metro",
        "flight", "airline", "indigo", "air india", "taxi", "cab", "fuel",
        "petrol", "diesel", "gas station", "toll", "parking", "travel",
        "ticket", "boarding",
    ],
    "Entertainment": [
        "movie", "cinema", "pvr", "inox", "theatre", "theater", "netflix",
        "spotify", "prime video", "hotstar", "game", "gaming", "concert",
        "event", "amusement", "bowling",
    ],
    "Shopping": [
        "clothing", "apparel", "fashion", "shoes", "footwear", "myntra",
        "ajio", "amazon", "flipkart", "electronics", "mobile", "laptop",
        "furniture", "ikea", "decathlon", "lifestyle", "pantaloons",
        "tv", "television", "appliance", "headphone", "earphone", "charger",
    ],
    "Utilities": [
        "electricity", "water bill", "broadband", "internet", "wifi",
        "recharge", "postpaid", "prepaid", "airtel", "jio", "vodafone",
        "bsnl", "gas bill", "cylinder", "utility", "bill payment",
    ],
    "Health": [
        "pharmacy", "medical", "medicine", "chemist", "apollo", "hospital",
        "clinic", "doctor", "diagnostic", "lab test", "dental", "optical",
        "pharma",
    ],
}

DEFAULT_CATEGORY = "Others"

# Pre-compile one word-boundary pattern per keyword.
_COMPILED = {
    category: [
        (kw, re.compile(r"\b" + re.escape(kw) + r"\b", re.IGNORECASE))
        for kw in keywords
    ]
    for category, keywords in CATEGORY_KEYWORDS.items()
}


def score_categories(text):
    """Keyword hit count per category, for categories that matched at all."""
    if not text:
        return {}
    scores = {}
    for category, patterns in _COMPILED.items():
        hits = sum(1 for _kw, pattern in patterns if pattern.search(text))
        if hits:
            scores[category] = hits
    return scores


def categorize(text):
    """Best-matching category name, or "Others" when nothing matches."""
    scores = score_categories(text)
    if not scores:
        return DEFAULT_CATEGORY
    # max() keeps the first-seen key on ties, and dicts preserve insertion
    # order, so ties fall to the earlier category in CATEGORY_KEYWORDS.
    return max(scores, key=lambda category: scores[category])
