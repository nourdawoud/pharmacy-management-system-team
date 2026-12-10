from datetime import date, timedelta
from flask import Blueprint, render_template
from app.auth import login_required


def get_inventory_status(connection, as_of=None, near_expiry_days=30):
    """Return active medicine records grouped by stock and expiry status."""
    if near_expiry_days < 0:
        raise ValueError("near_expiry_days must be zero or greater")
    today = as_of or date.today()
    expiry_limit = today + timedelta(days=near_expiry_days)
    rows = connection.execute(
        """SELECT id, name, generic_name, category, manufacturer, batch_number, price, quantity, reorder_level, expiry_date
           FROM medicines WHERE is_active = 1 ORDER BY name COLLATE NOCASE"""
    ).fetchall()
    medicines, low_stock, expired, expiring_soon = [], [], [], []
    for row in rows:
        medicine = dict(row) if hasattr(row, "keys") else {
            "id": row[0], "name": row[1], "generic_name": row[2], "category": row[3],
            "manufacturer": row[4], "batch_number": row[5], "price": row[6],
            "quantity": row[7], "reorder_level": row[8], "expiry_date": row[9],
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
    return {"medicines": medicines, "low_stock": low_stock, "expired": expired,
            "expiring_soon": expiring_soon, "near_expiry_days": near_expiry_days, "as_of": today, "expiry_limit": expiry_limit}


def create_inventory_blueprint(get_db):
    inventory = Blueprint("inventory", __name__)

    @inventory.get("/inventory")
    @login_required
    def inventory_page():
        connection = get_db()
        try:
            status = get_inventory_status(connection)
            return render_template("inventory.html", **status)
        finally:
            connection.close()
    return inventory
