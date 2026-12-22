"""Tests for integrated sales transactions and authenticated routes."""
import pytest

from app import create_app, db
from app.auth import create_admin_user
from app.medicines import InsufficientStockError, add_medicine
from app.sales import InvalidSaleError, SaleNotFoundError, create_sale, get_receipt
from tests.helpers import DatabaseTestCase


class SalesIntegrationTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
        self.client = self.app.test_client()
        create_admin_user("admin", "test-password")
        self.medicine_id = add_medicine({
            "name": "Sales Test Medicine", "category": "Test",
            "price": "25", "quantity": "10",
        })

    def login(self):
        return self.client.post("/login", data={
            "username": "admin", "password": "test-password"
        }, follow_redirects=True)

    def stock(self):
        conn = db.get_connection()
        try:
            return conn.execute(
                "SELECT quantity FROM medicines WHERE id = ?", (self.medicine_id,)
            ).fetchone()["quantity"]
        finally:
            conn.close()


    def test_expired_medicine_is_rejected_without_saving_sale_or_deducting_stock(self):
        from datetime import date, timedelta

        expired_id = add_medicine({
            "name": "Expired Test Medicine", "category": "Test",
            "price": "10", "quantity": "5",
            "expiry_date": (date.today() - timedelta(days=1)).isoformat(),
        })
        with self.assertRaisesRegex(InvalidSaleError, "Cannot sell expired medicine"):
            create_sale([{"medicine_id": expired_id, "quantity": 2}])

        conn = db.get_connection()
        try:
            self.assertEqual(conn.execute(
                "SELECT quantity FROM medicines WHERE id = ?", (expired_id,)
            ).fetchone()["quantity"], 5)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)
        finally:
            conn.close()

    def test_mixed_basket_with_expired_medicine_rolls_back_entire_sale(self):
        from datetime import date, timedelta

        expired_id = add_medicine({
            "name": "Expired Test Medicine", "category": "Test",
            "price": "10", "quantity": "5",
            "expiry_date": (date.today() - timedelta(days=1)).isoformat(),
        })
        with self.assertRaisesRegex(InvalidSaleError, "Cannot sell expired medicine"):
            create_sale([
                {"medicine_id": self.medicine_id, "quantity": 2},
                {"medicine_id": expired_id, "quantity": 1},
            ])

        conn = db.get_connection()
        try:
            self.assertEqual(conn.execute(
                "SELECT quantity FROM medicines WHERE id = ?", (self.medicine_id,)
            ).fetchone()["quantity"], 10)
            self.assertEqual(conn.execute(
                "SELECT quantity FROM medicines WHERE id = ?", (expired_id,)
            ).fetchone()["quantity"], 5)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)
        finally:
            conn.close()

    def test_medicine_expiring_today_can_be_sold(self):
        from datetime import date

        today_id = add_medicine({
            "name": "Expires Today Medicine", "category": "Test",
            "price": "10", "quantity": "5",
            "expiry_date": date.today().isoformat(),
        })
        sale_id = create_sale([{"medicine_id": today_id, "quantity": 1}])
        self.assertEqual(get_receipt(sale_id)["total"], 10.0)

    def test_sale_saves_receipt_and_deducts_stock(self):
        sale_id = create_sale([{"medicine_id": self.medicine_id, "quantity": 2}])
        receipt = get_receipt(sale_id)
        self.assertEqual(receipt["total"], 50.0)
        self.assertEqual(receipt["items"][0]["unit_price"], 25.0)
        self.assertEqual(self.stock(), 8)

    def test_invalid_quantity_is_rejected_without_sale(self):
        with self.assertRaises(InvalidSaleError):
            create_sale([{"medicine_id": self.medicine_id, "quantity": 0}])
        self.assertEqual(self.stock(), 10)

    def test_insufficient_stock_rolls_back_sale(self):
        with self.assertRaises(InsufficientStockError):
            create_sale([{"medicine_id": self.medicine_id, "quantity": 11}])
        self.assertEqual(self.stock(), 10)
        conn = db.get_connection()
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)
        finally:
            conn.close()

    def test_browser_cannot_access_sales_or_receipt_without_login(self):
        self.assertEqual(self.client.get("/sales").status_code, 302)
        self.assertEqual(self.client.post("/sales/checkout", data={}).status_code, 302)

    def test_authenticated_sales_page_and_checkout(self):
        self.login()
        response = self.client.get("/sales")
        self.assertEqual(response.status_code, 200)
        response = self.client.post("/sales/checkout", data={
            "medicine_id": str(self.medicine_id), "quantity": "2"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Receipt", response.data)
        self.assertEqual(self.stock(), 8)

    def test_missing_receipt_returns_not_found(self):
        with self.assertRaises(SaleNotFoundError):
            get_receipt(999999)

    def test_checkout_receipt_is_not_opened_automatically(self):
        from pathlib import Path

        sales_script = (
            Path(__file__).resolve().parents[1] / "static" / "js" / "sales.js"
        ).read_text(encoding="utf-8")

        # A successful checkout should show its confirmation toast only.
        self.assertNotIn("showInvoice(sale)", sales_script)
        self.assertNotIn("showInvoice(ls)", sales_script)

        # Users must still be able to open or print receipts manually.
        self.assertIn(
            "showInvoice(s, b.getAttribute('data-action') === 'print')",
            sales_script,
        )


    def test_percentage_discount_and_tax_are_calculated_correctly(self):
        sale_id = create_sale(
            [{"medicine_id": self.medicine_id, "quantity": 2}],
            discount_value=10,
            discount_type="percent",
            apply_tax=True,
            tax_rate=14,
        )
        receipt = get_receipt(sale_id)
        self.assertEqual(receipt["subtotal"], 50.0)
        self.assertEqual(receipt["discount_amount"], 5.0)
        self.assertEqual(receipt["tax_amount"], 6.3)
        self.assertEqual(receipt["total"], 51.3)

    def test_fixed_discount_is_applied_before_tax(self):
        sale_id = create_sale(
            [{"medicine_id": self.medicine_id, "quantity": 2}],
            discount_value=5,
            discount_type="amount",
            apply_tax=True,
            tax_rate=10,
        )
        receipt = get_receipt(sale_id)
        self.assertEqual(receipt["discount_amount"], 5.0)
        self.assertEqual(receipt["tax_amount"], 4.5)
        self.assertEqual(receipt["total"], 49.5)

    def test_discount_cannot_exceed_subtotal(self):
        with self.assertRaisesRegex(InvalidSaleError, "Discount cannot exceed"):
            create_sale(
                [{"medicine_id": self.medicine_id, "quantity": 1}],
                discount_value=26,
            )
        self.assertEqual(self.stock(), 10)

    def test_percentage_discount_cannot_exceed_one_hundred(self):
        with self.assertRaisesRegex(InvalidSaleError, "cannot exceed 100"):
            create_sale(
                [{"medicine_id": self.medicine_id, "quantity": 1}],
                discount_value=101,
                discount_type="percent",
            )
        self.assertEqual(self.stock(), 10)

    def test_invalid_payment_method_is_rejected(self):
        with self.assertRaisesRegex(InvalidSaleError, "valid payment method"):
            create_sale(
                [{"medicine_id": self.medicine_id, "quantity": 1}],
                payment_method="cheque",
            )
        self.assertEqual(self.stock(), 10)

    def test_invalid_tax_rate_is_rejected(self):
        with self.assertRaisesRegex(InvalidSaleError, "Tax rate must be between"):
            create_sale(
                [{"medicine_id": self.medicine_id, "quantity": 1}],
                apply_tax=True,
                tax_rate=101,
            )
        self.assertEqual(self.stock(), 10)


    def test_checkout_rejects_non_numeric_quantity_without_creating_sale(self):
        self.login()
        response = self.client.post("/sales/checkout", data={
            "medicine_id": str(self.medicine_id),
            "quantity": "two",
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.stock(), 10)
        conn = db.get_connection()
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)
        finally:
            conn.close()

    def test_receipt_preserves_customer_and_payment_details(self):
        sale_id = create_sale(
            [{"medicine_id": self.medicine_id, "quantity": 1}],
            customer_name="  Test Customer  ",
            customer_phone="  01012345678 ",
            payment_method="card",
        )
        receipt = get_receipt(sale_id)
        self.assertEqual(receipt["customer_name"], "Test Customer")
        self.assertEqual(receipt["customer_phone"], "01012345678")
        self.assertEqual(receipt["payment_method"], "card")


    def test_boolean_medicine_ids_and_quantities_are_rejected(self):
        for item in (
            {"medicine_id": True, "quantity": 1},
            {"medicine_id": self.medicine_id, "quantity": True},
        ):
            with self.subTest(item=item):
                with self.assertRaises(InvalidSaleError):
                    create_sale([item])
        self.assertEqual(self.stock(), 10)

    def test_duplicate_medicine_lines_are_combined_in_receipt(self):
        sale_id = create_sale([
            {"medicine_id": self.medicine_id, "quantity": 2},
            {"medicine_id": self.medicine_id, "quantity": 3},
        ])
        receipt = get_receipt(sale_id)
        self.assertEqual(len(receipt["items"]), 1)
        self.assertEqual(receipt["items"][0]["quantity"], 5)
        self.assertEqual(self.stock(), 5)

    def test_duplicate_lines_cannot_oversell_combined_stock(self):
        with self.assertRaises(InsufficientStockError):
            create_sale([
                {"medicine_id": self.medicine_id, "quantity": 7},
                {"medicine_id": self.medicine_id, "quantity": 4},
            ])
        self.assertEqual(self.stock(), 10)
        conn = db.get_connection()
        try:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM sales").fetchone()[0], 0)
        finally:
            conn.close()

    def test_non_finite_and_negative_discounts_are_rejected(self):
        for value in (-1, float("nan"), float("inf"), "not-a-number"):
            with self.subTest(discount=value):
                with self.assertRaises(InvalidSaleError):
                    create_sale(
                        [{"medicine_id": self.medicine_id, "quantity": 1}],
                        discount_value=value,
                    )
        self.assertEqual(self.stock(), 10)
