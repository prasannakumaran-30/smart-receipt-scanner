"""JSON persistence and analytics aggregation."""
import json
import os

import config
import store


def test_empty_store_reads_as_empty_list():
    assert store.load() == []


def test_summary_of_empty_store():
    assert store.summary() == {"count": 0, "total_sum": 0.0, "by_category": {}}


def test_add_assigns_id_and_timestamp():
    record = store.add(10.5, "Food", filename="r.png")
    assert record["amount"] == 10.5
    assert record["category"] == "Food"
    assert record["filename"] == "r.png"
    assert record["id"]
    assert record["created_at"]
    assert store.load() == [record]


def test_summary_totals_by_category():
    store.add(10.0, "Food")
    store.add(5.5, "Food")
    store.add(20.0, "Travel")

    assert store.summary() == {
        "count": 3,
        "total_sum": 35.5,
        "by_category": {"Food": 15.5, "Travel": 20.0},
    }


def test_records_without_amount_are_ignored_in_summary():
    store.save_all([
        {"amount": 10.0, "category": "Food"},
        {"amount": None, "category": "Food"},
        {"category": "Food"},
        "not even a dict",
    ])
    summary = store.summary()
    assert summary["count"] == 1
    assert summary["total_sum"] == 10.0


def test_booleans_are_not_counted_as_amounts():
    """bool is a subclass of int -- it must not slip through as money."""
    store.save_all([{"amount": True, "category": "Food"}])
    assert store.summary()["count"] == 0


def test_corrupt_file_degrades_to_empty_rather_than_raising():
    with open(config.DATA_FILE, "w", encoding="utf-8") as fh:
        fh.write("{ this is not json")
    assert store.load() == []
    assert store.summary()["count"] == 0


def test_non_list_json_is_ignored():
    with open(config.DATA_FILE, "w", encoding="utf-8") as fh:
        json.dump({"unexpected": "shape"}, fh)
    assert store.load() == []


def test_write_is_atomic_and_leaves_no_temp_files():
    store.add(1.0, "Food")
    directory = os.path.dirname(config.DATA_FILE)
    leftovers = [f for f in os.listdir(directory) if f.startswith(".data-")]
    assert leftovers == []


def test_store_survives_a_reload():
    store.add(42.0, "Travel")
    assert store.load()[0]["amount"] == 42.0
    # Re-reading from disk returns the same content.
    assert json.load(open(config.DATA_FILE, encoding="utf-8"))[0]["amount"] == 42.0


def test_update_changes_amount_and_category():
    record = store.add(10.0, "Food")
    updated = store.update(record["id"], amount=12.5, category="Groceries")
    assert updated["amount"] == 12.5
    assert updated["category"] == "Groceries"
    assert store.load()[0]["amount"] == 12.5


def test_update_leaves_unspecified_fields_alone():
    record = store.add(10.0, "Food")
    store.update(record["id"], category="Travel")
    assert store.load()[0]["amount"] == 10.0
    assert store.load()[0]["category"] == "Travel"


def test_update_unknown_id_returns_none():
    assert store.update("does-not-exist", amount=1.0) is None


def test_delete_removes_only_the_matching_record():
    keep = store.add(10.0, "Food")
    gone = store.add(20.0, "Travel")
    assert store.delete(gone["id"]) is True
    remaining = store.load()
    assert len(remaining) == 1
    assert remaining[0]["id"] == keep["id"]


def test_delete_unknown_id_returns_false():
    assert store.delete("does-not-exist") is False
