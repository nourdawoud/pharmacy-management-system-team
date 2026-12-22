"""Tests for sales history, reporting, customer lookup, and exports."""
import csv
from io import StringIO

from app import create_app
from app.auth import create_admin_user
from app.medicines import add_medicine
from app.sales import create_sale
from tests.helpers import DatabaseTestCase


class SalesManagementTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
        self.client = self.app.test_client()
        create_admin_user("admin", "test-password")
        self.panadol_id = add_medicine({
            "name": "Panadol", "category": "Painkillers",
            "price": "25", "quantity": "20",
        })
        self.vitamin_id = add_medicine({
            "name": "Vitamin C", "category": "Vitamins",
            "price": "40", "quantity": "20",
        })
        create_sale(
            [{"medicine_id": self.panadol_id, "quantity": 2}],
            customer_name="Alice", customer_phone="01011111111",
            payment_method="cash",
        )
        create_sale(
            [{"medicine_id": self.panadol_id, "quantity": 1},
             {"medicine_id": self.vitamin_id, "quantity": 2}],
            customer_name="Bob", customer_phone="01022222222",
            payment_method="card",
        )
        self.client.post("/login", data={
            "username": "admin", "password": "test-password"
        }, follow_redirects=True)

    def test_history_returns_paginated_invoice_summaries(self):
        response = self.client.get("/sales/history?per_page=1&page=1")
        self.assertEqual(response.status_code, 200)
        data = response.get_json()
        self.assertEqual(data["total"], 2)
        self.assertEqual(data["per_page"], 1)
        self.assertEqual(len(data["sales"]), 1)
        self.assertEqual(data["sales"][0]["customer"], "Bob")

    def test_history_searches_customer_and_phone(self):
        by_name = self.client.get("/sales/history?q=Alice").get_json()
        by_phone = self.client.get("/sales/history?q=01022222222").get_json()
        self.assertEqual(by_name["total"], 1)
        self.assertEqual(by_name["sales"][0]["customer"], "Alice")
        self.assertEqual(by_phone["total"], 1)
        self.assertEqual(by_phone["sales"][0]["customer"], "Bob")

    def test_history_filters_by_payment_method(self):
        response = self.client.get("/sales/history?payment_method=card")
        data = response.get_json()
        self.assertEqual(data["total"], 1)
        self.assertEqual(data["sales"][0]["payment_method"], "card")

    def test_history_rejects_invalid_date_range(self):
        response = self.client.get(
            "/sales/history?start_date=2026-12-31&end_date=2026-01-01"
        )
        self.assertEqual(response.status_code, 400)

    def test_history_rejects_invalid_payment_filter(self):
        response = self.client.get("/sales/history?payment_method=crypto")
        self.assertEqual(response.status_code, 400)

    def test_csv_export_contains_invoice_and_payment_columns(self):
        response = self.client.get("/sales/export.csv?payment_method=cash")
        self.assertEqual(response.status_code, 200)
        self.assertIn("text/csv", response.content_type)
        rows = list(csv.reader(StringIO(response.get_data(as_text=True))))
        self.assertEqual(rows[0][0], "Invoice")
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[1][2], "Alice")

    def test_summary_report_calculates_revenue_and_transaction_count(self):
        data = self.client.get("/sales/reports/summary").get_json()
        self.assertEqual(data["transactions"], 2)
        self.assertEqual(data["revenue"], 130.0)
        self.assertEqual(data["average_sale"], 65.0)

    def test_payment_report_groups_sales_by_method(self):
        data = self.client.get("/sales/reports/payment-methods").get_json()
        methods = {row["payment_method"]: row for row in data["payment_methods"]}
        self.assertEqual(methods["cash"]["transactions"], 1)
        self.assertEqual(methods["card"]["revenue"], 105.0)

    def test_top_products_report_ranks_units_sold(self):
        data = self.client.get("/sales/reports/top-products").get_json()
        self.assertEqual(data["products"][0]["name"], "Panadol")
        self.assertEqual(data["products"][0]["units_sold"], 3)
        self.assertEqual(data["products"][1]["name"], "Vitamin C")

    def test_customer_history_returns_invoices_and_total_spent(self):
        data = self.client.get(
            "/sales/customers/01011111111/history"
        ).get_json()
        self.assertEqual(data["transactions"], 1)
        self.assertEqual(data["total_spent"], 50.0)
        self.assertEqual(data["sales"][0]["customer"] if "customer" in data["sales"][0] else data["sales"][0]["total"], 50.0)

    def test_customer_history_rejects_empty_phone(self):
        response = self.client.get("/sales/customers/%20/history")
        self.assertEqual(response.status_code, 400)

    def test_management_endpoints_require_login(self):
        self.client.get("/logout", follow_redirects=True)
        for url in (
            "/sales/history",
            "/sales/export.csv",
            "/sales/reports/summary",
            "/sales/reports/payment-methods",
            "/sales/reports/top-products",
            "/sales/customers/01011111111/history",
        ):
            with self.subTest(url=url):
                response = self.client.get(url)
                self.assertIn(response.status_code, (302, 401))
