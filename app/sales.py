"""Sales and billing with atomic stock deduction and server-side totals."""
import math
from datetime import date
from app.db import get_connection
from app.medicines import InsufficientStockError, MedicineNotFoundError, adjust_quantity


class InvalidSaleError(ValueError):
    """The sale request is malformed."""


class SaleNotFoundError(LookupError):
    """No sale with that id."""


def _is_int(value):
    return isinstance(value, int) and not isinstance(value, bool)


def _validate_items(items):
    if not isinstance(items, (list, tuple)) or not items:
        raise InvalidSaleError("A sale needs at least one item.")
    merged = {}
    for item in items:
        try:
            medicine_id, quantity = item["medicine_id"], item["quantity"]
        except (KeyError, TypeError):
            raise InvalidSaleError("Each item needs a medicine_id and a quantity.")
        if not _is_int(medicine_id):
            raise InvalidSaleError("medicine_id must be an integer.")
        if not _is_int(quantity) or quantity <= 0:
            raise InvalidSaleError("quantity must be a positive whole number.")
        merged[medicine_id] = merged.get(medicine_id, 0) + quantity
    return merged


def create_sale(items, user_id=None, customer_name="", customer_phone="",
                payment_method="cash", discount_value=0, discount_type="amount",
                apply_tax=False, tax_rate=14.0):
    """Save sale metadata, invoice lines and stock deductions in one transaction."""
    merged = _validate_items(items)
    try:
        discount_value = float(discount_value or 0)
        tax_rate = float(tax_rate)
    except (TypeError, ValueError):
        raise InvalidSaleError("Discount and tax rate must be numeric.")
    if not math.isfinite(discount_value) or discount_value < 0:
        raise InvalidSaleError("Discount must be a finite non-negative number.")
    if not math.isfinite(tax_rate) or tax_rate < 0 or tax_rate > 100:
        raise InvalidSaleError("Tax rate must be between 0 and 100.")
    if discount_type not in ("percent", "amount"):
        raise InvalidSaleError("Choose a valid discount type.")
    if payment_method not in ("cash", "card", "wallet", "insurance"):
        raise InvalidSaleError("Choose a valid payment method.")
    customer_name = (customer_name or "").strip()[:200]
    customer_phone = (customer_phone or "").strip()[:40]

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")
        lines = []
        for medicine_id, quantity in sorted(merged.items()):
            row = conn.execute(
                "SELECT price, expiry_date FROM medicines WHERE id = ? AND is_active = 1",
                (medicine_id,),
            ).fetchone()
            if row is None:
                raise MedicineNotFoundError(f"Medicine {medicine_id} not found")
            expiry_date = row["expiry_date"]
            if expiry_date and expiry_date < date.today().isoformat():
                raise InvalidSaleError(
                    f"Cannot sell expired medicine (ID {medicine_id})."
                )
            price = float(row["price"])
            lines.append((medicine_id, quantity, price, round(price * quantity, 2)))
        subtotal = round(sum(line[3] for line in lines), 2)
        if discount_type == "percent":
            if discount_value > 100:
                raise InvalidSaleError("Percentage discount cannot exceed 100%.")
            discount = round(subtotal * discount_value / 100, 2)
        else:
            discount = round(discount_value, 2)
        if discount > subtotal:
            raise InvalidSaleError("Discount cannot exceed the sale subtotal.")
        tax = round((subtotal - discount) * tax_rate / 100, 2) if apply_tax else 0.0
        total = round(subtotal - discount + tax, 2)

        sale_id = conn.execute(
            "INSERT INTO sales (user_id, total) VALUES (?, ?)", (user_id, total)
        ).lastrowid
        conn.execute(
            """INSERT INTO sale_details
               (sale_id, customer_name, customer_phone, payment_method,
                subtotal, discount_amount, tax_amount, tax_rate)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (sale_id, customer_name or None, customer_phone or None,
             payment_method, subtotal, discount, tax, tax_rate if apply_tax else 0),
        )
        for medicine_id, quantity, unit_price, line_total in lines:
            conn.execute(
                """INSERT INTO sale_items
                   (sale_id, medicine_id, quantity, unit_price, line_total)
                   VALUES (?, ?, ?, ?, ?)""",
                (sale_id, medicine_id, quantity, unit_price, line_total),
            )
            adjust_quantity(medicine_id, -quantity, conn=conn)
        conn.commit()
        return sale_id
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_receipt(sale_id):
    conn = get_connection()
    try:
        sale = conn.execute("SELECT * FROM sales WHERE id = ?", (sale_id,)).fetchone()
        if sale is None:
            raise SaleNotFoundError(f"Sale {sale_id} not found")
        details = conn.execute(
            "SELECT * FROM sale_details WHERE sale_id = ?", (sale_id,)
        ).fetchone()
        rows = conn.execute(
            """SELECT m.name, si.quantity, si.unit_price, si.line_total
               FROM sale_items si JOIN medicines m ON m.id = si.medicine_id
               WHERE si.sale_id = ? ORDER BY si.id""",
            (sale_id,),
        ).fetchall()
        meta = dict(details) if details else {}
        return {
            "sale_id": sale["id"], "date": sale["sale_date"], "user_id": sale["user_id"],
            "items": [dict(r) for r in rows], "total": sale["total"],
            "customer_name": meta.get("customer_name") or "Walk-in",
            "customer_phone": meta.get("customer_phone") or "",
            "payment_method": meta.get("payment_method") or "cash",
            "subtotal": meta.get("subtotal", sale["total"]),
            "discount_amount": meta.get("discount_amount", 0),
            "tax_amount": meta.get("tax_amount", 0),
            "tax_rate": meta.get("tax_rate", 0),
        }
    finally:
        conn.close()


def format_receipt(receipt, width=46):
    line = "-" * width
    out = ["PHARMACY RECEIPT".center(width), line,
           f"Sale #{receipt['sale_id']}", f"Date: {receipt['date']}",
           f"Customer: {receipt['customer_name']}", f"Payment: {receipt['payment_method']}",
           line, f"{'Item':<22}{'Qty':>4}{'Price':>9}{'Total':>11}"]
    for item in receipt["items"]:
        out.append(f"{item['name'][:21]:<22}{item['quantity']:>4}"
                   f"{item['unit_price']:>9.2f}{item['line_total']:>11.2f}")
    out += [line, f"{'Subtotal':<35}{receipt['subtotal']:>11.2f}",
            f"{'Discount':<35}{receipt['discount_amount']:>11.2f}",
            f"{'Tax':<35}{receipt['tax_amount']:>11.2f}",
            f"{'GRAND TOTAL':<35}{receipt['total']:>11.2f}", line]
    return "\n".join(out)


class InvalidReturnError(ValueError):
    """The requested return is invalid or exceeds the purchased quantity."""


def return_sale_item(sale_id, sale_item_id, quantity, reason, returned_by=None):
    """Record a partial/full item return and restore stock atomically."""
    if not _is_int(sale_id) or sale_id <= 0:
        raise InvalidReturnError("A valid sale ID is required.")
    if not _is_int(sale_item_id) or sale_item_id <= 0:
        raise InvalidReturnError("A valid sale item ID is required.")
    if not _is_int(quantity) or quantity <= 0:
        raise InvalidReturnError("Return quantity must be a positive whole number.")
    reason = (reason or "").strip()
    if not reason or len(reason) > 500:
        raise InvalidReturnError("Provide a return reason (maximum 500 characters).")

    conn = get_connection()
    try:
        conn.execute("BEGIN IMMEDIATE")

        sale = conn.execute(
            "SELECT 1 FROM sales WHERE id=?",
            (sale_id,),
        ).fetchone()

        if sale is None:
            raise SaleNotFoundError(f"Sale {sale_id} not found")

        item = conn.execute(
            """SELECT si.id, si.medicine_id, si.quantity, m.name
               FROM sale_items si JOIN medicines m ON m.id=si.medicine_id
               WHERE si.id=? AND si.sale_id=?""",
            (sale_item_id, sale_id),
        ).fetchone()

        if item is None:
            raise InvalidReturnError("This item does not belong to the selected sale.")

        returned = conn.execute(
            "SELECT COALESCE(SUM(quantity), 0) FROM sale_returns WHERE sale_item_id=?",
            (sale_item_id,),
        ).fetchone()[0]

        remaining = item["quantity"] - returned
        if quantity > remaining:
            raise InvalidReturnError(
                f"Only {remaining} unit(s) remain eligible for return."
            )

        return_id = conn.execute(
            """INSERT INTO sale_returns
               (sale_id, sale_item_id, quantity, reason, returned_by)
               VALUES (?, ?, ?, ?, ?)""",
            (sale_id, sale_item_id, quantity, reason, returned_by),
        ).lastrowid

        adjust_quantity(item["medicine_id"], quantity, conn=conn, allow_inactive=True)
        conn.commit()
        return return_id

    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def get_sale_returns(sale_id):
    """List return records for an invoice, including the returned medicine name."""
    conn = get_connection()
    try:
        if conn.execute("SELECT 1 FROM sales WHERE id=?", (sale_id,)).fetchone() is None:
            raise SaleNotFoundError(f"Sale {sale_id} not found")
        rows = conn.execute(
            """SELECT sr.id, sr.sale_item_id, sr.quantity, sr.reason, sr.created_at,
                      m.name AS medicine_name
               FROM sale_returns sr
               JOIN sale_items si ON si.id=sr.sale_item_id
               JOIN medicines m ON m.id=si.medicine_id
               WHERE sr.sale_id=? ORDER BY sr.id""",
            (sale_id,),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()
