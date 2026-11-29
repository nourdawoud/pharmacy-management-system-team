import sqlite3
import unittest

from supplier_purchase_management import SupplierPurchaseManager


class TestSupplierPurchaseManager(unittest.TestCase):
    def setUp(self):
        # Shared in-memory SQLite database for testing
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

        # Insert sample medicines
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

        # Wrapper connection so closing inside manager doesn't destroy :memory: DB during test
        class NonClosingConnection:
            def __init__(self, real_conn):
                self._real_conn = real_conn

            def close(self):
                pass

            def __getattr__(self, item):
                return getattr(self._real_conn, item)

        self.manager = SupplierPurchaseManager(
            connection_factory=lambda: NonClosingConnection(self.conn)
        )
        self.supplier = self.manager.add_supplier("El Ezaby Distribution", "01098765432")

    def tearDown(self):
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

    def test_pending_purchase_updates_stock_when_marked_arrived(self):
        purchase = self.manager.record_purchase(
            supplier_id=self.supplier["id"],
            medicine_id=self.cataflam_id,
            quantity=25,
            unit_price=35.0,
            arrived=False,
        )
        # Stock should not change before arrival
        self.assertEqual(self.manager.get_medicine_stock(self.cataflam_id), 10)

        self.manager.mark_purchase_arrived(purchase["id"])
        self.assertEqual(self.manager.get_medicine_stock(self.cataflam_id), 35)

    def test_purchase_history_tracking(self):
        self.manager.record_purchase(self.supplier["id"], self.augmentin_id, 10, 75.0)
        self.manager.record_purchase(self.supplier["id"], self.cataflam_id, 15, 35.0)

        history = self.manager.get_purchase_history(supplier_id=self.supplier["id"])
        self.assertEqual(len(history), 2)


if __name__ == "__main__":
    unittest.main()
