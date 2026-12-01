"""Append-only JSON record of processed receipts, used by the analytics page.

Writes go through a temp file and os.replace so a crash mid-write cannot leave
a truncated, unparseable data.json behind -- the original failure mode of the
first version, which also swallowed the error with a bare except.
"""
import json
import os
import tempfile
import uuid
from datetime import datetime, timezone

import config


def _path():
    # Read at call time so tests can point DATA_FILE somewhere temporary.
    return config.DATA_FILE


def load():
    """Every stored record. Returns [] when the file is absent or corrupt."""
    path = _path()
    if not os.path.exists(path):
        return []
    try:
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (json.JSONDecodeError, OSError, UnicodeDecodeError):
        # A corrupt file should degrade the analytics page, not break uploads.
        return []
    return data if isinstance(data, list) else []


def save_all(records):
    """Atomically replace the store with `records`."""
    path = _path()
    directory = os.path.dirname(os.path.abspath(path)) or "."
    os.makedirs(directory, exist_ok=True)

    handle, tmp = tempfile.mkstemp(dir=directory, prefix=".data-", suffix=".json")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as fh:
            json.dump(records, fh, indent=2)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def add(amount, category, filename=None):
    """Record one processed receipt and return the stored entry."""
    record = {
        "id": uuid.uuid4().hex,
        "amount": amount,
        "category": category,
        "filename": filename,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    records = load()
    records.append(record)
    save_all(records)
    return record


def update(record_id, amount=None, category=None):
    """Patch an existing record's amount and/or category.

    OCR gets the total right about 6 times out of 10 (see benchmark/), so a
    wrong entry needs a way to be fixed rather than permanently skewing the
    analytics. Returns the updated record, or None if record_id doesn't exist.
    Leaves fields the caller didn't pass untouched.
    """
    records = load()
    for item in records:
        if isinstance(item, dict) and item.get("id") == record_id:
            if amount is not None:
                item["amount"] = amount
            if category is not None:
                item["category"] = category
            save_all(records)
            return item
    return None


def delete(record_id):
    """Remove a record by id. Returns True if something was removed."""
    records = load()
    remaining = [r for r in records if not (isinstance(r, dict) and r.get("id") == record_id)]
    if len(remaining) == len(records):
        return False
    save_all(remaining)
    return True


def summary():
    """Totals for the analytics endpoint, ignoring records with no amount."""
    totals = {}
    total_sum = 0.0
    count = 0

    for item in load():
        if not isinstance(item, dict):
            continue
        amount = item.get("amount")
        if not isinstance(amount, (int, float)) or isinstance(amount, bool):
            continue
        category = item.get("category") or "Others"
        total_sum += amount
        count += 1
        totals[category] = round(totals.get(category, 0.0) + amount, 2)

    return {
        "count": count,
        "total_sum": round(total_sum, 2),
        "by_category": totals,
    }
