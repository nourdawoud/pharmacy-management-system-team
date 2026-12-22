"""Tests for integrated supplier/purchase management and stock updates."""
from app import create_app, db
from app.auth import create_admin_user
from app.medicines import add_medicine, deactivate_medicine
from supplier_purchase_management import SupplierPurchaseManager
from tests.helpers import DatabaseTestCase


class SupplierPurchaseIntegrationTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
        self.client = self.app.test_client()
        create_admin_user("admin", "test-password")
        self.manager = SupplierPurchaseManager()
        self.medicine_id = add_medicine({
            "name": "Purchase Test Medicine", "category": "Test",
            "price": "40", "quantity": "10",
        })
        self.supplier = self.manager.add_supplier("Test Supplier")

    def test_arrived_purchase_increases_shared_stock(self):
        purchase = self.manager.record_purchase(
            self.supplier["id"], self.medicine_id, 5, 30.0, arrived=True
        )
        self.assertEqual(purchase["total_cost"], 150.0)
        self.assertEqual(self.manager.get_medicine_stock(self.medicine_id), 15)

    def test_pending_purchase_updates_stock_only_once_on_arrival(self):
        purchase = self.manager.record_purchase(
            self.supplier["id"], self.medicine_id, 7, 30.0, arrived=False
        )
        self.assertEqual(self.manager.get_medicine_stock(self.medicine_id), 10)
        self.manager.mark_purchase_arrived(purchase["id"])
        self.manager.mark_purchase_arrived(purchase["id"])
        self.assertEqual(self.manager.get_medicine_stock(self.medicine_id), 17)


    def test_concurrent_arrival_requests_update_stock_only_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        purchase = self.manager.record_purchase(
            self.supplier["id"], self.medicine_id, 7, 30.0, arrived=False
        )
        barrier = Barrier(2)

        def receive():
            barrier.wait()
            return self.manager.mark_purchase_arrived(purchase["id"])

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(lambda _: receive(), range(2)))

        self.assertEqual(self.manager.get_medicine_stock(self.medicine_id), 17)
        self.assertTrue(all(result["arrived"] == 1 for result in results))
        self.assertTrue(all(result["stock_updated"] == 1 for result in results))

    def test_pending_purchase_can_be_received_after_medicine_is_deactivated(self):
        purchase = self.manager.record_purchase(
            self.supplier["id"], self.medicine_id, 4, 30.0, arrived=False
        )
        deactivate_medicine(self.medicine_id)

        received = self.manager.mark_purchase_arrived(purchase["id"])
        self.manager.mark_purchase_arrived(purchase["id"])

        self.assertEqual(received["arrived"], 1)
        self.assertEqual(self.manager.get_medicine_stock(self.medicine_id), 14)

    def test_invalid_purchase_values_are_rejected(self):
        for quantity in (0, -1, 1.5, True):
            with self.subTest(quantity=quantity):
                with self.assertRaises(ValueError):
                    self.manager.record_purchase(
                        self.supplier["id"], self.medicine_id, quantity, 10.0
                    )
        for price in (-1, float("inf"), float("nan"), True):
            with self.subTest(price=price):
                with self.assertRaises(ValueError):
                    self.manager.record_purchase(
                        self.supplier["id"], self.medicine_id, 1, price
                    )
        self.assertEqual(self.manager.get_medicine_stock(self.medicine_id), 10)

    def test_purchase_history_filters_by_supplier(self):
        self.manager.record_purchase(self.supplier["id"], self.medicine_id, 2, 15.0)
        history = self.manager.get_purchase_history(supplier_id=self.supplier["id"])
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0]["medicine_id"], self.medicine_id)

    def test_supplier_page_requires_login_and_renders_after_login(self):
        self.assertEqual(self.client.get("/suppliers").status_code, 302)
        self.client.post("/login", data={
            "username": "admin", "password": "test-password"
        })
        response = self.client.get("/suppliers")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Test Supplier", response.data)
