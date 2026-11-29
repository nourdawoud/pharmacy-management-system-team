from app.db import get_connection


class MedicineNotFoundError(Exception):
    """The medicine doesn't exist or has been deleted."""


class InsufficientStockError(Exception):
    """The change would make the quantity negative."""


def get_medicine(medicine_id):
    """Return one active medicine as a dict, or None if not found."""
    conn = get_connection()
    try:
        row = conn.execute(
            "SELECT * FROM medicines WHERE id = ? AND is_active = 1",
            (medicine_id,),
        ).fetchone()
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

def adjust_quantity(medicine_id, delta, conn=None):
    """
    Add (delta > 0) or remove (delta < 0) stock and return the new quantity.

    Purchases call it with a positive number, sales with a negative one.
    Pass `conn` to run inside the caller's transaction, so recording a sale
    and reducing stock succeed or fail together. The caller then commits.
    """
    if isinstance(delta, bool) or not isinstance(delta, int) or delta == 0:
        raise ValueError("delta must be a non-zero integer")

    own_conn = conn is None
    if own_conn:
        conn = get_connection()
    try:
        row = conn.execute(
            "SELECT quantity FROM medicines WHERE id = ? AND is_active = 1",
            (medicine_id,),
        ).fetchone()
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