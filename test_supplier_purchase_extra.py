import os
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from app.db import get_connection, init_db
from supplier_purchase_management import SupplierPurchaseManager


class TestSupplierPurchaseExtra(unittest.TestCase):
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

    def test_add_supplier_rejects_blank_name_and_strips_fields(self):
        with self.assertRaises(ValueError):
            self.manager.add_supplier("   ")

        created = self.manager.add_supplier(
            name="  Seif Pharmacy  ",
            phone=" 01011223344 ",
            email=" seif@example.com ",
            address=" Dokki, Giza ",
        )
        self.assertEqual(created["name"], "Seif Pharmacy")
        self.assertEqual(created["phone"], "01011223344")
        self.assertEqual(created["email"], "seif@example.com")
        self.assertEqual(created["address"], "Dokki, Giza")

    def test_list_suppliers_active_only_filter(self):
        second_supplier = self.manager.add_supplier("Inactive Supplier")
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE suppliers SET is_active = 0 WHERE id = ?",
                (second_supplier["id"],),
            )
            conn.commit()
        finally:
            conn.close()

        active_list = self.manager.list_suppliers(active_only=True)
        all_list = self.manager.list_suppliers(active_only=False)

        self.assertEqual(len(active_list), 1)
        self.assertEqual(active_list[0]["id"], self.supplier["id"])
        self.assertEqual(len(all_list), 2)

    def test_get_purchase_history_filters_by_supplier_and_medicine(self):
        other_supplier = self.manager.add_supplier("United Pharma")

        self.manager.record_purchase(self.supplier["id"], self.augmentin_id, 10, 75.0)
        self.manager.record_purchase(other_supplier["id"], self.augmentin_id, 5, 70.0)
        self.manager.record_purchase(other_supplier["id"], self.cataflam_id, 8, 35.0)

        by_supplier = self.manager.get_purchase_history(supplier_id=other_supplier["id"])
        self.assertEqual(len(by_supplier), 2)
        self.assertTrue(all(item["supplier_id"] == other_supplier["id"] for item in by_supplier))

        by_medicine = self.manager.get_purchase_history(medicine_id=self.cataflam_id)
        self.assertEqual(len(by_medicine), 1)
        self.assertEqual(by_medicine[0]["medicine_id"], self.cataflam_id)

        with self.assertRaises(ValueError):
            self.manager.get_purchase_history(supplier_id=-1)

    def test_mark_purchase_arrived_and_get_stock_raise_for_missing_ids(self):
        with self.assertRaises(ValueError):
            self.manager.mark_purchase_arrived(9999)

        with self.assertRaises(ValueError):
            self.manager.get_medicine_stock(9999)


if __name__ == "__main__":
    unittest.main()
