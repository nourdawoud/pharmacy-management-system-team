"""Sales & billing.

create_sale() records a sale, its items, and the stock deduction in ONE
transaction. If anything fails, nothing is saved and no stock changes.
"""
from app.db import get_connection
from app.medicines import InsufficientStockError, MedicineNotFoundError, adjust_quantity


class InvalidSaleError(ValueError):
    """The sale request is malformed (empty, bad quantity, bad medicine id...)."""


class SaleNotFoundError(LookupError):
    """No sale with that id."""


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_items(items):
    """Check the request and merge duplicate medicines. Returns {medicine_id: quantity}."""
    if not isinstance(items, (list, tuple)) or len(items) == 0:
        raise InvalidSaleError("A sale needs at least one item.")

    merged = {}
    for item in items:
        try:
            medicine_id = item["medicine_id"]
            quantity = item["quantity"]
        except (KeyError, TypeError):
            raise InvalidSaleError("Each item needs a medicine_id and a quantity.")
        if not _is_int(medicine_id):
            raise InvalidSaleError("medicine_id must be an integer.")
        if not _is_int(quantity) or quantity <= 0:
            raise InvalidSaleError("quantity must be a positive whole number.")
        merged[medicine_id] = merged.get(medicine_id, 0) + quantity
    return merged


def create_sale(items, user_id=None):
    """Record a sale and deduct stock. Returns the new sale id.

    items:   [{"medicine_id": 1, "quantity": 2}, ...]
             Prices and totals are NEVER taken from the caller; they are read
             from the database here.
    user_id: the authenticated user (None until authentication is integrated).

    Raises InvalidSaleError, MedicineNotFoundError or InsufficientStockError.
    On any error the whole sale is rolled back.
    """
    merged = _validate_items(items)

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")  # take the write lock before reading stock

        # 1. Look up prices on the server and calculate every line.
        lines = []
        for medicine_id, quantity in sorted(merged.items()):
            row = conn.execute(
                "SELECT price FROM medicines WHERE id = ? AND is_active = 1",
                (medicine_id,),
            ).fetchone()
            if row is None:
                raise MedicineNotFoundError(f"Medicine {medicine_id} not found")
            unit_price = row["price"]
            lines.append((medicine_id, quantity, unit_price, round(unit_price * quantity, 2)))

        total = round(sum(line[3] for line in lines), 2)

        # 2. Sale record, then its items.
        sale_id = conn.execute(
            "INSERT INTO sales (user_id, total) VALUES (?, ?)", (user_id, total)
        ).lastrowid

        for medicine_id, quantity, unit_price, line_total in lines:
            conn.execute(
                """INSERT INTO sale_items
                   (sale_id, medicine_id, quantity, unit_price, line_total)
                   VALUES (?, ?, ?, ?, ?)""",
                (sale_id, medicine_id, quantity, unit_price, line_total),
            )
            # 3. Deduct stock inside the SAME transaction (raises if not enough).
            adjust_quantity(medicine_id, -quantity, conn=conn)

        conn.commit()
        return sale_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_receipt(sale_id):
    """Receipt data built from the saved sale (prices as they were at sale time)."""
    conn = get_connection()
    try:
        sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if sale is None:
            raise SaleNotFoundError(f"Sale {sale_id} not found")
        rows = conn.execute(
            """SELECT m.name, si.quantity, si.unit_price, si.line_total
               FROM sale_items si
               JOIN medicines m ON m.id = si.medicine_id
               WHERE si.sale_id = ?
               ORDER BY si.id""",
            (sale_id,),
        ).fetchall()
        return {
            "sale_id": sale["id"],
            "date": sale["sale_date"],
            "user_id": sale["user_id"],
            "items": [dict(r) for r in rows],
            "total": sale["total"],
        }
    finally:
        conn.close()


def format_receipt(receipt, width=46):
    """Plain-text version of a receipt (for printing or showing on a page)."""
    line = "-" * width
    out = [
        "PHARMACY RECEIPT".center(width),
        line,
        f"Sale #{receipt['sale_id']}",
        f"Date: {receipt['date']}",
        line,
        f"{'Item':<22}{'Qty':>4}{'Price':>9}{'Total':>11}",
    ]
    for item in receipt["items"]:
        out.append(
            f"{item['name'][:21]:<22}{item['quantity']:>4}"
            f"{item['unit_price']:>9.2f}{item['line_total']:>11.2f}"
        )
    out += [line, f"{'GRAND TOTAL':<35}{receipt['total']:>11.2f}", line]
    return "\n".join(out)
