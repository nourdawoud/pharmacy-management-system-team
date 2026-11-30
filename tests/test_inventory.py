import sqlite3
from datetime import date

from inventory import get_inventory_status


def make_database():
    connection = sqlite3.connect(":memory:")
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE medicines (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            quantity INTEGER NOT NULL,
            reorder_level INTEGER NOT NULL,
            expiry_date TEXT,
            is_active INTEGER NOT NULL DEFAULT 1
        )
        """
    )
    connection.executemany(
        """
        INSERT INTO medicines
            (id, name, quantity, reorder_level, expiry_date, is_active)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        [
            (1, "Low stock", 4, 5, "2027-02-01", 1),
            (2, "Expired", 20, 5, "2026-05-01", 1),
            (3, "Expiring today", 10, 5, "2026-11-29", 1),
            (4, "Expiring soon", 10, 5, "2026-12-10", 1),
            (5, "Normal", 10, 5, "2027-02-01", 1),
            (6, "No expiry", 10, 5, None, 1),
            (7, "Inactive medicine", 1, 5, "2026-11-29", 0),
        ],
    )
    return connection


def test_inventory_alert_groups():
    connection = make_database()
    result = get_inventory_status(connection, as_of=date(2026, 11, 29))

    assert [item["name"] for item in result["low_stock"]] == ["Low stock"]
    assert [item["name"] for item in result["expired"]] == ["Expired"]
    assert [item["name"] for item in result["expiring_soon"]] == [
        "Expiring soon",
        "Expiring today",
    ]
    assert len(result["medicines"]) == 6
    assert "Inactive medicine" not in [item["name"] for item in result["medicines"]]
    connection.close()


def test_expiry_window_can_be_changed():
    connection = make_database()
    result = get_inventory_status(
        connection,
        as_of=date(2026, 11, 29),
        near_expiry_days=5,
    )

    assert [item["name"] for item in result["expiring_soon"]] == [
        "Expiring today"
    ]
    connection.close()


def test_negative_expiry_window_is_rejected():
    connection = make_database()

    try:
        get_inventory_status(
            connection,
            as_of=date(2026, 11, 29),
            near_expiry_days=-1,
        )
    except ValueError as error:
        assert str(error) == "near_expiry_days must be zero or greater"
    else:
        raise AssertionError("Expected ValueError")
    finally:
        connection.close()
