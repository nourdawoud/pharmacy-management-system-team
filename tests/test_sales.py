import pytest
from flask import Flask

import app.db as app_db
from app.medicines import InsufficientStockError, MedicineNotFoundError
from app.sales import (
    InvalidSaleError,
    SaleNotFoundError,
    create_sale,
    format_receipt,
    get_receipt,
)
from app.sales_routes import sales_bp

PANADOL, BRUFEN, OTRIVIN = 1, 2, 3  # ids in the test database


@pytest.fixture
def db(tmp_path, monkeypatch):
    """A fresh temporary database per test (never touches pharmacy.db)."""
    monkeypatch.setattr(app_db, "DB_PATH", tmp_path / "test.db")
    app_db.init_db()
    conn = app_db.get_connection()
    conn.executemany(
        "INSERT INTO medicines (name, category, price, quantity) VALUES (?, ?, ?, ?)",
        [
            ("Panadol", "Painkillers", 25.0, 10),
            ("Brufen", "Painkillers", 42.5, 5),
            ("Otrivin", "Cold & Flu", 48.0, 0),
        ],
    )
    conn.commit()
    conn.close()


def stock(medicine_id):
    conn = app_db.get_connection()
    try:
        return conn.execute(
            "SELECT quantity FROM medicines WHERE id = ?", (medicine_id,)
        ).fetchone()[0]
    finally:
        conn.close()


def count(table):
    conn = app_db.get_connection()
    try:
        return conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
    finally:
        conn.close()


# ---------- successful sale ----------

def test_successful_sale(db):
    sale_id = create_sale([{"medicine_id": PANADOL, "quantity": 2}], user_id=7)

    receipt = get_receipt(sale_id)
    assert receipt["sale_id"] == sale_id
    assert receipt["date"]
    assert receipt["user_id"] == 7
    assert receipt["total"] == 50.0
    assert receipt["items"] == [
        {"name": "Panadol", "quantity": 2, "unit_price": 25.0, "line_total": 50.0}
    ]
    assert stock(PANADOL) == 8


def test_user_id_is_optional(db):
    sale_id = create_sale([{"medicine_id": PANADOL, "quantity": 1}])
    assert get_receipt(sale_id)["user_id"] is None


# ---------- multiple items & totals ----------

def test_multiple_items_and_total(db):
    sale_id = create_sale(
        [{"medicine_id": PANADOL, "quantity": 2}, {"medicine_id": BRUFEN, "quantity": 1}]
    )
    receipt = get_receipt(sale_id)
    assert len(receipt["items"]) == 2
    assert receipt["total"] == 92.5  # 2 * 25.0 + 1 * 42.5
    assert stock(PANADOL) == 8
    assert stock(BRUFEN) == 4


def test_duplicate_lines_are_merged_before_checking_stock(db):
    sale_id = create_sale(
        [{"medicine_id": PANADOL, "quantity": 3}, {"medicine_id": PANADOL, "quantity": 4}]
    )
    receipt = get_receipt(sale_id)
    assert receipt["items"][0]["quantity"] == 7
    assert stock(PANADOL) == 3
    with pytest.raises(InsufficientStockError):  # 3 left, asking for 2 + 2
        create_sale(
            [{"medicine_id": PANADOL, "quantity": 2}, {"medicine_id": PANADOL, "quantity": 2}]
        )


def test_total_is_calculated_on_the_server_not_from_the_request(db):
    sale_id = create_sale(
        [{"medicine_id": PANADOL, "quantity": 2, "price": 0.01, "unit_price": 0.01}]
    )
    assert get_receipt(sale_id)["total"] == 50.0


def test_total_equals_sum_of_saved_line_totals(db):
    sale_id = create_sale(
        [{"medicine_id": PANADOL, "quantity": 3}, {"medicine_id": BRUFEN, "quantity": 3}]
    )
    receipt = get_receipt(sale_id)
    assert receipt["total"] == round(sum(i["line_total"] for i in receipt["items"]), 2)
    assert receipt["total"] == 202.5


def test_unit_price_is_saved_at_time_of_sale(db):
    sale_id = create_sale([{"medicine_id": PANADOL, "quantity": 1}])
    conn = app_db.get_connection()
    conn.execute("UPDATE medicines SET price = 99 WHERE id = ?", (PANADOL,))
    conn.commit()
    conn.close()
    receipt = get_receipt(sale_id)
    assert receipt["items"][0]["unit_price"] == 25.0
    assert receipt["total"] == 25.0


# ---------- invalid input ----------

@pytest.mark.parametrize("bad_quantity", [0, -1, 1.5, "2", None, True])
def test_invalid_quantities_are_rejected(db, bad_quantity):
    with pytest.raises(InvalidSaleError):
        create_sale([{"medicine_id": PANADOL, "quantity": bad_quantity}])
    assert count("sales") == 0
    assert stock(PANADOL) == 10


@pytest.mark.parametrize(
    "bad_items",
    [None, [], "panadol", [{"quantity": 1}], [{"medicine_id": PANADOL}], [{"medicine_id": "1", "quantity": 1}]],
)
def test_invalid_item_lists_are_rejected(db, bad_items):
    with pytest.raises(InvalidSaleError):
        create_sale(bad_items)
    assert count("sales") == 0


def test_unknown_medicine_is_rejected_and_rolled_back(db):
    with pytest.raises(MedicineNotFoundError):
        create_sale(
            [{"medicine_id": PANADOL, "quantity": 1}, {"medicine_id": 999, "quantity": 1}]
        )
    assert count("sales") == 0
    assert count("sale_items") == 0
    assert stock(PANADOL) == 10


# ---------- overselling & rollback ----------

def test_insufficient_stock_is_rejected(db):
    with pytest.raises(InsufficientStockError):
        create_sale([{"medicine_id": BRUFEN, "quantity": 6}])  # only 5
    assert stock(BRUFEN) == 5
    assert count("sales") == 0


def test_out_of_stock_medicine_cannot_be_sold(db):
    with pytest.raises(InsufficientStockError):
        create_sale([{"medicine_id": OTRIVIN, "quantity": 1}])


def test_failed_sale_rolls_back_everything(db):
    """Item 1 is fine, item 2 is not: no sale, no items, and NO stock deducted."""
    with pytest.raises(InsufficientStockError):
        create_sale(
            [{"medicine_id": PANADOL, "quantity": 4}, {"medicine_id": BRUFEN, "quantity": 50}]
        )
    assert stock(PANADOL) == 10  # the first item was NOT left deducted
    assert stock(BRUFEN) == 5
    assert count("sales") == 0
    assert count("sale_items") == 0


def test_can_sell_exactly_the_remaining_stock(db):
    create_sale([{"medicine_id": BRUFEN, "quantity": 5}])
    assert stock(BRUFEN) == 0


# ---------- receipt ----------

def test_receipt_text_contains_required_fields(db):
    sale_id = create_sale(
        [{"medicine_id": PANADOL, "quantity": 2}, {"medicine_id": BRUFEN, "quantity": 1}]
    )
    text = format_receipt(get_receipt(sale_id))
    for expected in [f"Sale #{sale_id}", "Date:", "Panadol", "Brufen", "25.00", "42.50", "50.00", "92.50", "GRAND TOTAL"]:
        assert expected in text


def test_receipt_for_missing_sale(db):
    with pytest.raises(SaleNotFoundError):
        get_receipt(12345)


# ---------- routes ----------

@pytest.fixture
def client(db):
    flask_app = Flask(__name__)
    flask_app.register_blueprint(sales_bp)
    return flask_app.test_client()


def test_route_creates_sale_and_ignores_browser_totals(client):
    resp = client.post(
        "/sales",
        json={"total": 0.01, "items": [{"medicine_id": PANADOL, "quantity": 2, "price": 0.01}]},
    )
    assert resp.status_code == 201
    assert resp.get_json()["total"] == 50.0
    assert stock(PANADOL) == 8


def test_route_insufficient_stock_returns_409(client):
    resp = client.post("/sales", json={"items": [{"medicine_id": BRUFEN, "quantity": 99}]})
    assert resp.status_code == 409
    assert stock(BRUFEN) == 5


def test_route_invalid_quantity_returns_400(client):
    resp = client.post("/sales", json={"items": [{"medicine_id": PANADOL, "quantity": 0}]})
    assert resp.status_code == 400


def test_route_unknown_medicine_returns_404(client):
    resp = client.post("/sales", json={"items": [{"medicine_id": 999, "quantity": 1}]})
    assert resp.status_code == 404


def test_route_receipt_json_and_text(client):
    sale_id = client.post(
        "/sales", json={"items": [{"medicine_id": PANADOL, "quantity": 1}]}
    ).get_json()["sale_id"]
    assert client.get(f"/sales/{sale_id}/receipt").get_json()["total"] == 25.0
    text = client.get(f"/sales/{sale_id}/receipt?format=text")
    assert text.mimetype == "text/plain"
    assert "GRAND TOTAL" in text.get_data(as_text=True)
    assert client.get("/sales/999/receipt").status_code == 404
