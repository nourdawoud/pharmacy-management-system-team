
import unittest
from supplier_purchase_management import SupplierPurchaseManager


class TestSupplierPurchaseManager(unittest.TestCase):
    def setUp(self):
        self.manager = SupplierPurchaseManager()
        self.supplier = self.manager.add_supplier("El Ezaby Distribution", "01098765432")

    def test_add_and_list_suppliers(self):
        suppliers = self.manager.list_suppliers()
        self.assertEqual(len(suppliers), 1)
        self.assertEqual(suppliers[0]["name"], "El Ezaby Distribution")

    def test_record_purchase_and_update_stock(self):
        purchase = self.manager.record_purchase(
            supplier_id=self.supplier["id"],
            medicine_name="Augmentin 1g",
            quantity=30,
            unit_price=80.0,
            arrived=True,
        )
        self.assertEqual(purchase["total_cost"], 2400.0)
        self.assertEqual(self.manager.get_stock()["augmentin 1g"], 30)

    def test_pending_purchase_updates_stock_on_arrival(self):
        purchase = self.manager.record_purchase(
            supplier_id=self.supplier["id"],
            medicine_name="Cataflam",
            quantity=20,
            unit_price=40.0,
            arrived=False,
        )
        self.assertNotIn("cataflam", self.manager.get_stock())

        self.manager.mark_purchase_arrived(purchase["purchase_id"])
        self.assertEqual(self.manager.get_stock()["cataflam"], 20)

    def test_purchase_history_tracking(self):
        self.manager.record_purchase(self.supplier["id"], "Panadol", 10, 20.0)
        self.manager.record_purchase(self.supplier["id"], "Brufen", 15, 30.0)

        history = self.manager.get_purchase_history(supplier_id=self.supplier["id"])
        self.assertEqual(len(history), 2)


if __name__ == "__main__":
    unittest.main()
