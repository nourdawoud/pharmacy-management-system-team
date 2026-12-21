from datetime import date, timedelta
from flask import Blueprint, render_template, url_for, url_for
from app.auth import login_required


def get_inventory_status(connection, as_of=None, near_expiry_days=30):
    """Return active medicine records grouped by stock and expiry status.

    Optional catalog metadata is selected only when the connected database
    schema provides it. This keeps the inventory service compatible with the
    minimal schemas used by tests and with older local databases.
    """
    if near_expiry_days < 0:
        raise ValueError("near_expiry_days must be zero or greater")
    today = as_of or date.today()
    expiry_limit = today + timedelta(days=near_expiry_days)

    available_columns = {
        row[1] for row in connection.execute("PRAGMA table_info(medicines)").fetchall()
    }
    base_columns = ["id", "name", "quantity", "reorder_level", "expiry_date"]
    optional_columns = [
        "generic_name", "category", "manufacturer", "batch_number", "price"
    ]
    selected_columns = base_columns + [
        column for column in optional_columns if column in available_columns
    ]
    rows = connection.execute(
        "SELECT " + ", ".join(selected_columns) +
        " FROM medicines WHERE is_active = 1 ORDER BY name COLLATE NOCASE"
    ).fetchall()

    medicines, low_stock, expired, expiring_soon = [], [], [], []
    for row in rows:
        if hasattr(row, "keys"):
            medicine = dict(row)
        else:
            medicine = dict(zip(selected_columns, row))
        medicines.append(medicine)
        if medicine["quantity"] <= medicine["reorder_level"]:
            low_stock.append(medicine)
        expiry_value = medicine["expiry_date"]
        if not expiry_value:
            continue
        try:
            expiry = date.fromisoformat(str(expiry_value)[:10])
        except ValueError:
            continue
        if expiry < today:
            expired.append(medicine)
        elif today <= expiry <= expiry_limit:
            expiring_soon.append(medicine)

    return {
        "medicines": medicines,
        "low_stock": low_stock,
        "expired": expired,
        "expiring_soon": expiring_soon,
        "near_expiry_days": near_expiry_days,
        "as_of": today,
        "expiry_limit": expiry_limit,
    }


def create_inventory_blueprint(get_db):
    inventory = Blueprint("inventory", __name__)

    @inventory.get("/inventory")
    @login_required
    def inventory_page():
        connection = get_db()
        try:
            status = get_inventory_status(connection)
            today = status["as_of"]
            medicines = []
            for original in status["medicines"]:
                item = dict(original)
                expiry = item.get("expiry_date")
                days_left = None
                if expiry:
                    try:
                        days_left = (date.fromisoformat(str(expiry)[:10]) - today).days
                    except ValueError:
                        pass
                item.update({
                    "generic": item.get("generic_name") or "",
                    "batch": item.get("batch_number") or "",
                    "days_left": days_left,
                    "max_qty": max(
                        int(item.get("quantity") or 0),
                        int(item.get("reorder_level") or 0) * 3,
                        100,
                    ),
                    "edit_url": url_for("medicines.edit_page", medicine_id=item["id"]),
                    "restock_url": url_for("suppliers.index"),
                    "delete_url": url_for("medicines.deactivate", medicine_id=item["id"]),
                })
                medicines.append(item)
            categories = sorted({m["category"] for m in medicines if m.get("category")})
            return render_template(
                "inventory.html",
                medicines=medicines,
                categories=categories,
                currency="EGP",
                add_url=url_for("medicines.create_page"),
                kpis={
                    "total_skus": len(medicines),
                    "low_stock": len(status["low_stock"]),
                    "expiring": len(status["expiring_soon"]),
                    "out_of_stock": sum(
                        1 for m in medicines if int(m.get("quantity") or 0) <= 0
                    ),
                },
            )
        finally:
            connection.close()
    return inventory
