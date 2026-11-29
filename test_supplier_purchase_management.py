import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app.db import get_connection, init_db
from supplier_purchase_management import SupplierPurchaseManager


class TestSupplierPurchaseManager(unittest.TestCase):
    def setUp(self):
        self.db_fd, self.db_path = tempfile.mkstemp(suffix=".db")
        os.close(self.db_fd)

        self.db_patcher = patch("app.db.DB_PATH", self.db_path)
        self.db_patcher.start()

        init_db()

        conn = get_connection()
        try:
            with open("app/sql/02_suppliers_and_purchases.sql", "r", encoding="utf-8") as f:
                conn.executescript(f.read())

            cur = conn.execute(
                "INSERT INTO medicines (name, category, price, quantity) VALUES (?, ?, ?, ?)",
                ("Augmentin 1g", "Antibiotic", 95.0, 20),
            )
            self.augmentin_id = cur.lastrowid

            cur2 = conn.execute(
                "INSERT INTO medicines (name, category, price, quantity) VALUES (?, ?, ?, ?)",
                ("Cataflam", "Analgesic", 45.0, 10),
            )
            self.cataflam_id = cur2.lastrowid
            conn.commit()
        finally:
            conn.close()

        self.manager = SupplierPurchaseManager(connection_factory=get_connection)
        self.supplier = self.manager.add_supplier("El Ezaby Distribution", "01098765432")

    def tearDown(self):
        self.db_patcher.stop()
        if os.path.exists(self.db_path):
            os.remove(self.db_path)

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

        conn = get_connection()
        try:
            purchases_count = conn.execute("SELECT COUNT(*) FROM purchases").fetchone()[0]
        finally:
            conn.close()
        self.assertEqual(purchases_count, 0)
        self.assertEqual(self.manager.get_medicine_stock(self.augmentin_id), 20)

    def test_mark_purchase_arrived_rollback_when_stock_adjustment_fails(self):
        purchase = self.manager.record_purchase(
            supplier_id=self.supplier["id"],
            medicine_id=self.cataflam_id,
            quantity=5,
            unit_price=35.0,
            arrived=False,
        )
        self.assertEqual(self.manager.get_medicine_stock(self.cataflam_id), 10)

        with patch(
            "supplier_purchase_management.adjust_quantity",
            side_effect=RuntimeError("Stock adjustment failed"),
        ):
            with self.assertRaises(RuntimeError):
                self.manager.mark_purchase_arrived(purchase["id"])

        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT arrived, stock_updated FROM purchases WHERE id = ?",
                (purchase["id"],),
            ).fetchone()
        finally:
            conn.close()

        self.assertIsNotNone(row)
        self.assertEqual(row["arrived"], 0)
        self.assertEqual(row["stock_updated"], 0)
        self.assertEqual(self.manager.get_medicine_stock(self.cataflam_id), 10)

    def test_purchase_history_tracking(self):
        self.manager.record_purchase(self.supplier["id"], self.augmentin_id, 10, 75.0)
        self.manager.record_purchase(self.supplier["id"], self.cataflam_id, 15, 35.0)

        history = self.manager.get_purchase_history(supplier_id=self.supplier["id"])
        self.assertEqual(len(history), 2)


if __name__ == "__main__":
    unittest.main()
