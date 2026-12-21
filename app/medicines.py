"""Medicine management: validation, create / list / search / edit / deactivate,
plus the shared stock helpers used by purchases and sales.

Rules for every module that touches the ``medicines`` table:
- Filter on ``is_active = 1`` unless you deliberately need deactivated rows.
  Medicines are never physically deleted, so purchase and sales history stays valid.
- Change stock only through ``adjust_quantity()``. ``update_medicine()`` ignores quantity.
"""
import re
import sqlite3
from datetime import datetime

from app.db import get_connection


class MedicineNotFoundError(Exception):
    """The medicine doesn't exist, or it is deactivated."""


class InsufficientStockError(Exception):
    """The change would make the quantity negative."""


class ValidationError(ValueError):
    """Submitted medicine data is invalid.

    ``errors`` maps a field name to a message that is safe to show to the user.
    Problems that belong to no single field use the key ``"_"``.
    """

    def __init__(self, errors):
        if isinstance(errors, str):
            errors = {"_": errors}
        self.errors = dict(errors)
        super().__init__("; ".join(self.errors.values()))


# Fields a user can change when editing. Quantity is deliberately absent:
# stock only changes through adjust_quantity().
EDITABLE_FIELDS = (
    "name",
    "barcode",
    "generic_name",
    "category",
    "manufacturer",
    "price",
    "reorder_level",
    "expiry_date",
    "batch_number",
    "description",
)

_MAX_TEXT = 200
_MAX_DESCRIPTION = 1000
_MAX_NUMBER = 10_000_000
_MAX_PRICE = 1_000_000
_BARCODE_RE = re.compile(r"[A-Za-z0-9-]{1,32}")
_STATUS_SQL = {          # fixed fragments, never built from user input
    "active": "is_active = 1",
    "inactive": "is_active = 0",
    "all": "1 = 1",
}


# ---------------------------------------------------------------------------
# Reading
# ---------------------------------------------------------------------------

def get_medicine(medicine_id, include_inactive=False):
    """Return one medicine as a dict, or None. Deactivated medicines are hidden by default."""
    sql = "SELECT * FROM medicines WHERE id = ?"
    if not include_inactive:
        sql += " AND is_active = 1"
    conn = get_connection()
    try:
        row = conn.execute(sql, (medicine_id,)).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def get_medicine_by_barcode(barcode):
    """Exact barcode lookup for an active medicine. Returns a dict or None."""
    barcode = (barcode or "").strip()
    if not barcode:
        return None
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM medicines WHERE barcode = ? AND is_active = 1",
            (barcode,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def list_medicines(status="active"):
    """Return medicines sorted by name (case-insensitive), then id.

    status: "active" (default), "inactive" or "all".
    """
    where = _status_sql(status)
    conn = get_connection()
    try:
        rows = conn.execute(
            f"SELECT * FROM medicines WHERE {where} ORDER BY name COLLATE NOCASE, id"
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def search_medicines(query, status="active"):
    """Search name, generic name, barcode and category (case-insensitive, partial match).

    An empty query returns the same result as list_medicines(). Medicines whose
    barcode matches the query exactly are listed first, then the rest by name.
    """
    where = _status_sql(status)
    query = (query or "").strip()[:100]
    if not query:
        return list_medicines(status)

    pattern = "%" + _escape_like(query) + "%"
    conn = get_connection()
    try:
        rows = conn.execute(
            f"""
            SELECT * FROM medicines
            WHERE {where}
              AND (   name         LIKE ? ESCAPE '\\'
                   OR generic_name LIKE ? ESCAPE '\\'
                   OR barcode      LIKE ? ESCAPE '\\'
                   OR category     LIKE ? ESCAPE '\\')
            ORDER BY CASE WHEN barcode = ? THEN 0 ELSE 1 END,
                     name COLLATE NOCASE, id
            """,
            (pattern, pattern, pattern, pattern, query),
        ).fetchall()
        return [dict(row) for row in rows]
    finally:
        conn.close()


def _status_sql(status):
    try:
        return _STATUS_SQL[status]
    except KeyError:
        raise ValueError("status must be 'active', 'inactive' or 'all'")


def _escape_like(text):
    """Make %, _ and \\ in the search text match literally."""
    return text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


# ---------------------------------------------------------------------------
# Validation
# ---------------------------------------------------------------------------

def _text(value):
    """Strip text; blank becomes None."""
    if value is None:
        return None
    return str(value).strip() or None


def _text_field(data, key, label, errors, required=False, max_len=_MAX_TEXT):
    text = _text(data.get(key))
    if text is None:
        if required:
            errors[key] = f"{label} is required"
        return None
    if len(text) > max_len:
        errors[key] = f"{label} must be at most {max_len} characters"
        return None
    return text


def _int_field(data, key, label, errors, default=None):
    text = _text(data.get(key))
    if text is None:
        if default is None:
            errors[key] = f"{label} is required"
        return default
    if not re.fullmatch(r"-?\d+", text):
        errors[key] = f"{label} must be a whole number"
        return None
    number = int(text)
    if number < 0:
        errors[key] = f"{label} cannot be negative"
        return None
    if number > _MAX_NUMBER:
        errors[key] = f"{label} is too large"
        return None
    return number


def _price_field(data, errors):
    text = _text(data.get("price"))
    if text is None:
        errors["price"] = "Price is required"
        return None
    if not re.fullmatch(r"-?\d+(\.\d+)?", text):
        errors["price"] = "Price must be a number"
        return None
    price = float(text)
    if price < 0:
        errors["price"] = "Price cannot be negative"
        return None
    if price > _MAX_PRICE:
        errors["price"] = "Price is too large"
        return None
    return round(price, 2) + 0.0          # + 0.0 turns -0.0 into 0.0


def clean_medicine_data(data, include_quantity=True):
    """Validate and normalise submitted medicine data.

    Returns a dict ready for the database, or raises ValidationError listing
    every problem at once. Blank optional values become None (a blank barcode
    must be NULL, because the column is UNIQUE).
    """
    errors = {}

    clean = {
        "name": _text_field(data, "name", "Name", errors, required=True),
        "barcode": _text_field(data, "barcode", "Barcode", errors, max_len=32),
        "generic_name": _text_field(data, "generic_name", "Generic name", errors),
        "category": _text_field(data, "category", "Category", errors, required=True),
        "manufacturer": _text_field(data, "manufacturer", "Manufacturer", errors),
        "price": _price_field(data, errors),
        "reorder_level": _int_field(data, "reorder_level", "Reorder level", errors, default=10),
        "expiry_date": _text(data.get("expiry_date")),
        "batch_number": _text_field(data, "batch_number", "Batch number", errors),
        "description": _text_field(data, "description", "Description", errors,
                                   max_len=_MAX_DESCRIPTION),
    }
    if include_quantity:
        clean["quantity"] = _int_field(data, "quantity", "Quantity", errors, default=0)

    barcode = clean["barcode"]
    if barcode is not None and "barcode" not in errors and not _BARCODE_RE.fullmatch(barcode):
        errors["barcode"] = "Barcode may contain only letters, digits and hyphens"

    expiry = clean["expiry_date"]
    if expiry is not None:
        try:
            clean["expiry_date"] = datetime.strptime(expiry, "%Y-%m-%d").date().isoformat()
        except ValueError:
            errors["expiry_date"] = "Expiry date must be a real date in YYYY-MM-DD format"

    if errors:
        raise ValidationError(errors)
    return clean


def _ensure_barcode_free(conn, barcode, exclude_id=None):
    """Raise ValidationError if another medicine (even a deactivated one) uses this barcode."""
    row = conn.execute(
        "SELECT name, is_active FROM medicines WHERE barcode = ? AND id != ?",
        (barcode, exclude_id if exclude_id is not None else -1),
    ).fetchone()
    if row:
        owner = f"'{row['name']}'" + ("" if row["is_active"] else " (deactivated)")
        raise ValidationError({"barcode": f"Barcode {barcode} is already used by {owner}"})


def _duplicate_barcode_error(barcode):
    return ValidationError({"barcode": f"Barcode {barcode} is already used by another medicine"})


# ---------------------------------------------------------------------------
# Writing
# ---------------------------------------------------------------------------

def add_medicine(data):
    """Validate and insert a medicine. Returns the new medicine's id."""
    clean = clean_medicine_data(data)
    columns = ", ".join(clean)
    placeholders = ", ".join("?" for _ in clean)

    conn = get_connection()
    try:
        if clean["barcode"]:
            _ensure_barcode_free(conn, clean["barcode"])
        cursor = conn.execute(
            f"INSERT INTO medicines ({columns}) VALUES ({placeholders})",
            tuple(clean.values()),
        )
        conn.commit()
        return cursor.lastrowid
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        if "barcode" in str(exc):          # lost a race with another insert
            raise _duplicate_barcode_error(clean["barcode"])
        raise
    finally:
        conn.close()


def update_medicine(medicine_id, data):
    """Update the editable fields of an active medicine and bump updated_at.

    Only keys present in ``data`` change; everything else keeps its value.
    A ``quantity`` key is ignored: use adjust_quantity() for stock.
    """
    conn = get_connection()
    clean = None
    try:
        row = conn.execute(
            "SELECT * FROM medicines WHERE id = ? AND is_active = 1", (medicine_id,)
        ).fetchone()
        if row is None:
            raise MedicineNotFoundError(f"Medicine {medicine_id} not found")

        merged = {field: row[field] for field in EDITABLE_FIELDS}
        merged.update({k: v for k, v in data.items() if k in EDITABLE_FIELDS})
        clean = clean_medicine_data(merged, include_quantity=False)

        if clean["barcode"]:
            _ensure_barcode_free(conn, clean["barcode"], exclude_id=medicine_id)

        assignments = ", ".join(f"{field} = ?" for field in EDITABLE_FIELDS)
        conn.execute(
            f"UPDATE medicines SET {assignments}, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            tuple(clean[field] for field in EDITABLE_FIELDS) + (medicine_id,),
        )
        conn.commit()
    except sqlite3.IntegrityError as exc:
        conn.rollback()
        if clean and "barcode" in str(exc):
            raise _duplicate_barcode_error(clean["barcode"])
        raise
    finally:
        conn.close()


def deactivate_medicine(medicine_id):
    """Soft delete: set is_active = 0. The row stays so purchase and sales history remain valid."""
    _set_active(medicine_id, active=False)


def reactivate_medicine(medicine_id):
    """Undo deactivate_medicine()."""
    _set_active(medicine_id, active=True)


def _set_active(medicine_id, active):
    conn = get_connection()
    try:
        cursor = conn.execute(
            "UPDATE medicines SET is_active = ?, updated_at = CURRENT_TIMESTAMP "
            "WHERE id = ? AND is_active = ?",
            (1 if active else 0, medicine_id, 0 if active else 1),
        )
        if cursor.rowcount == 0:
            state = "deactivated" if active else "active"
            raise MedicineNotFoundError(f"No {state} medicine with id {medicine_id}")
        conn.commit()
    finally:
        conn.close()


# ---------------------------------------------------------------------------
# Stock (shared with purchases and sales)
# ---------------------------------------------------------------------------

def adjust_quantity(medicine_id, delta, conn=None, allow_inactive=False):
    """
    Add (delta > 0) or remove (delta < 0) stock and return the new quantity.

    Purchases call it with a positive number, sales with a negative one.
    Pass `conn` to run inside the caller's transaction, so recording a sale
    and reducing stock succeed or fail together. The caller then commits.
    Purchases may set allow_inactive=True to receive an already-ordered
    delivery after its medicine has been deactivated; the item remains inactive.
    """
    if isinstance(delta, bool) or not isinstance(delta, int) or delta == 0:
        raise ValueError("delta must be a non-zero integer")

    own_conn = conn is None
    if own_conn:
        conn = get_connection()
    try:
        query = "SELECT quantity FROM medicines WHERE id = ?"
        if not allow_inactive:
            query += " AND is_active = 1"
        row = conn.execute(query, (medicine_id,)).fetchone()
        if row is None:
            raise MedicineNotFoundError(f"Medicine {medicine_id} not found")

        new_quantity = row["quantity"] + delta
        if new_quantity < 0:
            raise InsufficientStockError(
                f"Only {row['quantity']} in stock, cannot remove {-delta}"
            )

        conn.execute(
            "UPDATE medicines SET quantity = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
            (new_quantity, medicine_id),
        )
        if own_conn:
            conn.commit()
        return new_quantity
    except Exception:
        if own_conn:
            conn.rollback()
        raise
    finally:
        if own_conn:
            conn.close()
