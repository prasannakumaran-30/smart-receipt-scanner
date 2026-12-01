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
