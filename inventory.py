from datetime import date, timedelta
from flask import Blueprint, render_template


def get_inventory_status(connection, as_of=None, near_expiry_days=30):
    """Return active medicine records grouped by stock and expiry status."""
    if near_expiry_days < 0:
        raise ValueError("near_expiry_days must be zero or greater")

    today = as_of or date.today()
    expiry_limit = today + timedelta(days=near_expiry_days)

    rows = connection.execute(
        """
        SELECT id, name, quantity, reorder_level, expiry_date
        FROM medicines
        WHERE is_active = 1
        ORDER BY name COLLATE NOCASE
        """
    ).fetchall()

    medicines = []
    low_stock = []
    expired = []
    expiring_soon = []

    for row in rows:
        medicine = dict(row) if hasattr(row, "keys") else {
            "id": row[0],
            "name": row[1],
            "quantity": row[2],
            "reorder_level": row[3],
            "expiry_date": row[4],
        }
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
    }


def create_inventory_blueprint(get_db):
    """Create the inventory page using the application's database getter."""
    inventory = Blueprint("inventory", __name__)

    @inventory.get("/inventory")
    def inventory_page():
        connection = get_db()
        try:
            status = get_inventory_status(connection)
            return render_template("inventory.html", **status)
        finally:
            connection.close()

    return inventory
