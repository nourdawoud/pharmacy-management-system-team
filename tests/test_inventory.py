"""Focused unit tests for integrated inventory status calculations."""
from datetime import date
import sqlite3

import pytest

from inventory import get_inventory_status


@pytest.fixture
def connection():
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE medicines (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            reorder_level INTEGER NOT NULL,
            expiry_date TEXT,
            is_active INTEGER NOT NULL DEFAULT 1
        )
    """)
    conn.executemany(
        """INSERT INTO medicines
           (id, name, quantity, reorder_level, expiry_date, is_active)
           VALUES (?, ?, ?, ?, ?, ?)""",
        [
            (1, "Low stock", 4, 5, "2027-02-01", 1),
            (2, "Expired", 20, 5, "2026-05-01", 1),
            (3, "Expires today", 10, 5, "2026-11-29", 1),
            (4, "Expires soon", 10, 5, "2026-12-10", 1),
            (5, "Normal", 10, 5, "2027-02-01", 1),
            (6, "No expiry", 10, 5, None, 1),
            (7, "Inactive", 0, 5, "2026-11-29", 0),
            (8, "Malformed expiry", 10, 5, "not-a-date", 1),
        ],
    )
    yield conn
    conn.close()


def test_groups_low_stock_expired_and_expiring_medicines(connection):
    result = get_inventory_status(connection, as_of=date(2026, 11, 29))
    assert [m["name"] for m in result["low_stock"]] == ["Low stock"]
    assert [m["name"] for m in result["expired"]] == ["Expired"]
    assert [m["name"] for m in result["expiring_soon"]] == ["Expires soon", "Expires today"]
    assert "Inactive" not in [m["name"] for m in result["medicines"]]
    assert "No expiry" not in [m["name"] for m in result["expired"]]
    assert "Malformed expiry" not in [m["name"] for m in result["expiring_soon"]]


def test_expiry_window_is_configurable(connection):
    result = get_inventory_status(connection, as_of=date(2026, 11, 29), near_expiry_days=5)
    assert [m["name"] for m in result["expiring_soon"]] == ["Expires today"]


def test_negative_expiry_window_is_rejected(connection):
    with pytest.raises(ValueError, match="near_expiry_days must be zero or greater"):
        get_inventory_status(connection, as_of=date(2026, 11, 29), near_expiry_days=-1)
