import sqlite3
import unittest
from unittest.mock import patch

from supplier_purchase_management import SupplierPurchaseManager


class TestSupplierPurchaseManager(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA foreign_keys = ON")

        self.conn.executescript(
            """
            CREATE TABLE medicines (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                category TEXT NOT NULL,
                price REAL NOT NULL,
                quantity INTEGER NOT NULL DEFAULT 0,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE suppliers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                phone TEXT,
                email TEXT,
                address TEXT,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE purchases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                supplier_id INTEGER NOT NULL REFERENCES suppliers(id),
                medicine_id INTEGER NOT NULL REFERENCES medicines(id),
                quantity INTEGER NOT NULL,
                unit_price REAL NOT NULL,
                total_cost REAL NOT NULL,
                arrived INTEGER NOT NULL DEFAULT 1,
                stock_updated INTEGER NOT NULL DEFAULT 0,
                purchased_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                arrived_at TEXT
            );
            """
        )

        cur = self.conn.execute(
            "INSERT INTO medicines (name, category, price, quantity) VALUES (?, ?, ?, ?)",
            ("Augmentin 1g", "Antibiotic", 95.0, 20),
        )
        self.augmentin_id = cur.lastrowid

        cur2 = self.conn.execute(
            "INSERT INTO medicines (name, category, price, quantity) VALUES (?, ?, ?, ?)",
            ("Cataflam", "Analgesic", 45.0, 10),
        )
        self.cataflam_id = cur2.lastrowid
        self.conn.commit()

        class NonClosingConnection:
            def __init__(self, real_conn):
                self._real_conn = real_conn

            def close(self):
                pass

            def __getattr__(self, item):
                return getattr(self._real_conn, item)

        def fake_adjust_quantity(medicine_id, delta, conn=None):
            target_conn = conn or self.conn
            target_conn.execute(
                """
                UPDATE medicines
                SET quantity = quantity + ?,
                    updated_at = CURRENT_TIMESTAMP
                WHERE id = ?
                """,
                (delta, medicine_id),
            )

        self.adjust_patcher = patch(
            "supplier_purchase_management.adjust_quantity",
            side_effect=fake_adjust_quantity,
        )
        self.adjust_patcher.start()

        self.manager = SupplierPurchaseManager(
            connection_factory=lambda: NonClosingConnection(self.conn)
        )
        self.supplier = self.manager.add_supplier("El Ezaby Distribution", "01098765432")

    def tearDown(self):
        self.adjust_patcher.stop()
        self.conn.close()

    def test_add_and_list_suppliers(self):
        suppliers = self.manager.list_suppliers()
        self.assertEqual(len(suppliers), 1)
        self.assertEqual(suppliers[0]["name"], "El Ezaby Distribution")

    def test_record_purchase_updates_shared_db_stock_by_medicine_id(self):
        purchase = self.manager.record_purchase(
            supplier_id=self.supplier["id"],
            medicine_id=self.augmentin_id,
            quantity=30,
            unit_price=80.0,
            arrived=True,
        )
        self.assertEqual(purchase["total_cost"], 2400.0)
        self.assertEqual(purchase["medicine_id"], self.augmentin_id)
        self.assertEqual(self.manager.get_medicine_stock(self.augmentin_id), 50)

    def test_reject_invalid_quantities_and_booleans(self):
        for invalid_qty in [2.5, 0, -5, True, False]:
            with self.subTest(quantity=invalid_qty):
                with self.assertRaises(ValueError):
                    self.manager.record_purchase(
                        supplier_id=self.supplier["id"],
                        medicine_id=self.augmentin_id,
                        quantity=invalid_qty,
                        unit_price=80.0,
                    )

    def test_reject_invalid_unit_price(self):
        for invalid_price in [-10.0, float("inf"), float("nan"), True]:
            with self.subTest(unit_price=invalid_price):
                with self.assertRaises(ValueError):
                    self.manager.record_purchase(
                        supplier_id=self.supplier["id"],
                        medicine_id=self.augmentin_id,
                        quantity=10,
                        unit_price=invalid_price,
                    )

    def test_reject_invalid_supplier_or_medicine_id(self):
        with self.assertRaises(ValueError):
            self.manager.record_purchase(
                supplier_id=9999,
                medicine_id=self.augmentin_id,
                quantity=10,
                unit_price=50.0,
            )

        with self.assertRaises(ValueError):
            self.manager.record_purchase(
                supplier_id=self.supplier["id"],
                medicine_id=9999,
                quantity=10,
                unit_price=50.0,
            )

    def test_pending_purchase_updates_stock_once_when_marked_arrived(self):
        purchase = self.manager.record_purchase(
            supplier_id=self.supplier["id"],
            medicine_id=self.cataflam_id,
            quantity=25,
            unit_price=35.0,
            arrived=False,
        )
        self.assertEqual(self.manager.get_medicine_stock(self.cataflam_id), 10)

        self.manager.mark_purchase_arrived(purchase["id"])
        self.assertEqual(self.manager.get_medicine_stock(self.cataflam_id), 35)

        self.manager.mark_purchase_arrived(purchase["id"])
        self.assertEqual(self.manager.get_medicine_stock(self.cataflam_id), 35)

    def test_transaction_rollback_when_stock_adjustment_fails(self):
        with patch(
            "supplier_purchase_management.adjust_quantity",
            side_effect=RuntimeError("Stock adjustment failed"),
        ):
            with self.assertRaises(RuntimeError):
                self.manager.record_purchase(
                    supplier_id=self.supplier["id"],
                    medicine_id=self.augmentin_id,
                    quantity=15,
                    unit_price=80.0,
                    arrived=True,
                )

        purchases_count = self.conn.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]
        self.assertEqual(purchases_count, 0)
        self.assertEqual(self.manager.get_medicine_stock(self.augmentin_id), 20)

    def test_purchase_history_tracking(self):
        self.manager.record_purchase(self.supplier["id"], self.augmentin_id, 10, 75.0)
        self.manager.record_purchase(self.supplier["id"], self.cataflam_id, 15, 35.0)

        history = self.manager.get_purchase_history(supplier_id=self.supplier["id"])
        self.assertEqual(len(history), 2)


if __name__ == "__main__":
    unittest.main()
