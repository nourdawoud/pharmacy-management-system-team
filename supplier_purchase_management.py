from datetime import datetime
import math
import sqlite3
from typing import Callable, Optional

from app.db import get_connection
from app.medicines import adjust_quantity


class SupplierPurchaseManager:
    def __init__(self, connection_factory: Callable[[], sqlite3.Connection] = get_connection):
        self._get_connection = connection_factory

    def _connect(self) -> sqlite3.Connection:
        conn = self._get_connection()
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @staticmethod
    def _validate_positive_int(value: int, field_name: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{field_name} must be a whole integer.")
        if value <= 0:
            raise ValueError(f"{field_name} must be greater than zero.")
        return value

    @staticmethod
    def _validate_non_negative_number(value: float, field_name: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"{field_name} must be a valid finite number.")
        numeric_value = float(value)
        if not math.isfinite(numeric_value) or numeric_value < 0:
            raise ValueError(f"{field_name} must be a finite non-negative number.")
        return numeric_value

    def add_supplier(
        self,
        name: str,
        phone: Optional[str] = None,
        email: Optional[str] = None,
        address: Optional[str] = None,
    ) -> dict:
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Supplier name is required.")

        conn = self._connect()
        try:
            cursor = conn.execute(
                """
                INSERT INTO suppliers (name, phone, email, address)
                VALUES (?, ?, ?, ?)
                """,
                (
                    clean_name,
                    phone.strip() if phone else None,
                    email.strip() if email else None,
                    address.strip() if address else None,
                ),
            )
            conn.commit()
            supplier_id = cursor.lastrowid
            row = conn.execute(
                "SELECT * FROM suppliers WHERE id = ?",
                (supplier_id,),
            ).fetchone()
            return dict(row)
        finally:
            conn.close()

    def list_suppliers(self, active_only: bool = True) -> list:
        conn = self._connect()
        try:
            if active_only:
                rows = conn.execute(
                    "SELECT * FROM suppliers WHERE is_active = 1 ORDER BY id ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM suppliers ORDER BY id ASC"
                ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def record_purchase(
        self,
        supplier_id: int,
        medicine_id: int,
        quantity: int,
        unit_price: float,
        arrived: bool = True,
    ) -> dict:
        self._validate_positive_int(supplier_id, "Supplier ID")
        self._validate_positive_int(medicine_id, "Medicine ID")
        self._validate_positive_int(quantity, "Quantity")
        valid_unit_price = self._validate_non_negative_number(unit_price, "Unit price")

        total_cost = round(quantity * valid_unit_price, 2)
        arrived_flag = 1 if arrived else 0
        stock_updated_flag = 1 if arrived else 0
        arrived_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S") if arrived else None

        conn = self._connect()
        try:
            supplier = conn.execute(
                "SELECT id FROM suppliers WHERE id = ? AND is_active = 1",
                (supplier_id,),
            ).fetchone()
            if not supplier:
                raise ValueError(f"Active supplier ID {supplier_id} not found.")

            medicine = conn.execute(
                "SELECT id, quantity FROM medicines WHERE id = ?",
                (medicine_id,),
            ).fetchone()
            if not medicine:
                raise ValueError(f"Medicine ID {medicine_id} not found.")

            cursor = conn.execute(
                """
                INSERT INTO purchases (
                    supplier_id,
                    medicine_id,
                    quantity,
                    unit_price,
                    total_cost,
                    arrived,
                    stock_updated,
                    arrived_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    supplier_id,
                    medicine_id,
                    quantity,
                    valid_unit_price,
                    total_cost,
                    arrived_flag,
                    stock_updated_flag,
                    arrived_at,
                ),
            )

            if arrived:
                adjust_quantity(medicine_id, quantity, conn=conn, allow_inactive=True)

            conn.commit()
            purchase_id = cursor.lastrowid
            row = conn.execute(
                """
                SELECT
                    p.*,
                    s.name AS supplier_name,
                    m.name AS medicine_name,
                    m.quantity AS current_medicine_quantity
                FROM purchases p
                JOIN suppliers s ON s.id = p.supplier_id
                JOIN medicines m ON m.id = p.medicine_id
                WHERE p.id = ?
                """,
                (purchase_id,),
            ).fetchone()
            return dict(row)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def mark_purchase_arrived(self, purchase_id: int) -> dict:
        self._validate_positive_int(purchase_id, "Purchase ID")

        conn = self._connect()
        try:
            # Acquire SQLite's write lock before reading/updating the purchase.
            # The conditional transition is the single winner; competing requests
            # see stock_updated=1 after the first transaction commits.
            conn.execute("BEGIN IMMEDIATE")
            purchase = conn.execute(
                "SELECT * FROM purchases WHERE id = ?",
                (purchase_id,),
            ).fetchone()
            if not purchase:
                raise ValueError(f"Purchase ID {purchase_id} not found.")

            transition = conn.execute(
                """
                UPDATE purchases
                SET arrived = 1,
                    stock_updated = 1,
                    arrived_at = COALESCE(arrived_at, CURRENT_TIMESTAMP)
                WHERE id = ? AND stock_updated = 0
                """,
                (purchase_id,),
            )
            if transition.rowcount == 1:
                adjust_quantity(
                    purchase["medicine_id"], purchase["quantity"],
                    conn=conn, allow_inactive=True
                )
            conn.commit()

            row = conn.execute(
                """
                SELECT
                    p.*,
                    s.name AS supplier_name,
                    m.name AS medicine_name,
                    m.quantity AS current_medicine_quantity
                FROM purchases p
                JOIN suppliers s ON s.id = p.supplier_id
                JOIN medicines m ON m.id = p.medicine_id
                WHERE p.id = ?
                """,
                (purchase_id,),
            ).fetchone()
            return dict(row)
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get_purchase_history(
        self,
        supplier_id: Optional[int] = None,
        medicine_id: Optional[int] = None,
    ) -> list:
        query = """
            SELECT
                p.*,
                s.name AS supplier_name,
                m.name AS medicine_name
            FROM purchases p
            JOIN suppliers s ON s.id = p.supplier_id
            JOIN medicines m ON m.id = p.medicine_id
            WHERE 1 = 1
        """
        params = []

        if supplier_id is not None:
            self._validate_positive_int(supplier_id, "Supplier ID")
            query += " AND p.supplier_id = ?"
            params.append(supplier_id)

        if medicine_id is not None:
            self._validate_positive_int(medicine_id, "Medicine ID")
            query += " AND p.medicine_id = ?"
            params.append(medicine_id)

        query += " ORDER BY p.id DESC"

        conn = self._connect()
        try:
            rows = conn.execute(query, params).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def get_medicine_stock(self, medicine_id: int) -> int:
        self._validate_positive_int(medicine_id, "Medicine ID")

        conn = self._connect()
        try:
            row = conn.execute(
                "SELECT quantity FROM medicines WHERE id = ?",
                (medicine_id,),
            ).fetchone()
            if not row:
                raise ValueError(f"Medicine ID {medicine_id} not found.")
            return int(row["quantity"])
        finally:
            conn.close()
