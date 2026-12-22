"""Tests for sales history, reporting, customer lookup, and exports."""
import csv
from io import StringIO

from app import create_app
from app.auth import create_admin_user
from app.medicines import add_medicine
from app.sales import create_sale
from tests.helpers import DatabaseTestCase


class SalesManagementTests(DatabaseTestCase):
    def test_sales_summary_reports_gross_revenue_before_returns(self):
    	response = self.client.get("/sales/reports/summary")

    	self.assertEqual(response.status_code, 200)
    	data = response.get_json()

    	self.assertEqual(data["transactions"], 2)
    	self.assertAlmostEqual(data["revenue"], 155.0)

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

    def test_sale_items_csv_escapes_medicine_name_and_category(self):
        from app.db import get_connection

        conn = get_connection()
        try:
            conn.execute(
                "UPDATE medicines SET name=?, category=? WHERE id=?",
                ("=HYPERLINK('https://example.com')", "@SUM(A1:A2)", self.panadol_id),
            )
            conn.commit()
        finally:
            conn.close()

        response = self.client.get("/sales/export/items.csv")

        self.assertEqual(response.status_code, 200)
        rows = list(csv.reader(StringIO(response.get_data(as_text=True))))

        exported_rows = [row for row in rows[1:] if row[2].startswith("'=")]
        self.assertTrue(exported_rows)
        self.assertEqual(exported_rows[0][2], "'=HYPERLINK('https://example.com')")
        self.assertEqual(exported_rows[0][3], "'@SUM(A1:A2)")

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
        self.assertEqual(data["revenue"], 155.0)
        self.assertEqual(data["average_sale"], 77.5)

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
        self.assertEqual(data["sales"][0]["total"], 50.0)

    def test_customer_history_rejects_empty_phone(self):
        response = self.client.get("/sales/customers/%20/history")
        self.assertEqual(response.status_code, 400)

    def test_management_endpoints_require_login(self):
        self.client.post("/logout", follow_redirects=True)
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


    def test_return_restores_stock_and_records_reason(self):
        conn = __import__("app.db", fromlist=["get_connection"]).get_connection()
        try:
            item_id = conn.execute(
                "SELECT id FROM sale_items ORDER BY id LIMIT 1"
            ).fetchone()["id"]
        finally:
            conn.close()
        response = self.client.post("/sales/1/returns", data={
            "sale_item_id": str(item_id), "quantity": "1",
            "reason": "Customer returned unopened pack",
        })
        self.assertEqual(response.status_code, 201)
        conn = __import__("app.db", fromlist=["get_connection"]).get_connection()
        try:
            quantity = conn.execute(
                "SELECT quantity FROM medicines WHERE id=?", (self.panadol_id,)
            ).fetchone()["quantity"]
        finally:
            conn.close()
        self.assertEqual(quantity, 18)
        returns = self.client.get("/sales/1/returns").get_json()["returns"]
        self.assertEqual(returns[0]["reason"], "Customer returned unopened pack")
        self.assertEqual(returns[0]["quantity"], 1)

    def test_return_cannot_exceed_unreturned_quantity(self):
        conn = __import__("app.db", fromlist=["get_connection"]).get_connection()
        try:
            item_id = conn.execute(
                "SELECT id FROM sale_items WHERE sale_id=1"
            ).fetchone()["id"]
        finally:
            conn.close()
        first = self.client.post("/sales/1/returns", data={
            "sale_item_id": str(item_id), "quantity": "2", "reason": "Return"
        })
        self.assertEqual(first.status_code, 201)
        second = self.client.post("/sales/1/returns", data={
            "sale_item_id": str(item_id), "quantity": "1", "reason": "Extra"
        })
        self.assertEqual(second.status_code, 400)

    def test_return_rejects_item_from_another_invoice(self):
        conn = __import__("app.db", fromlist=["get_connection"]).get_connection()
        try:
            item_id = conn.execute(
                "SELECT id FROM sale_items WHERE sale_id=2"
            ).fetchone()["id"]
        finally:
            conn.close()
        response = self.client.post("/sales/1/returns", data={
            "sale_item_id": str(item_id), "quantity": "1", "reason": "Wrong invoice"
        })
        self.assertEqual(response.status_code, 400)

    def test_return_for_nonexistent_sale_returns_404(self):
        response = self.client.post("/sales/999999/returns", data={
            "sale_item_id": "1",
            "quantity": "1",
            "reason": "Testing nonexistent sale",
        })

        self.assertEqual(response.status_code, 404)
        self.assertIn("Sale 999999 not found", response.get_json()["error"])

    def test_returns_endpoints_require_login(self):
        self.client.post("/logout", follow_redirects=True)
        self.assertIn(self.client.get("/sales/1/returns").status_code, (302, 401))
        self.assertIn(self.client.post("/sales/1/returns", data={}).status_code, (302, 401))


    def test_csv_export_escapes_spreadsheet_formula_prefixes(self):
        from app.db import get_connection

        conn = get_connection()
        try:
            conn.execute(
                "UPDATE sale_details SET customer_name=? WHERE sale_id=1",
                ("=HYPERLINK('https://example.com')",),
            )
            conn.commit()
        finally:
            conn.close()

        response = self.client.get("/sales/export.csv")
        rows = list(csv.reader(StringIO(response.get_data(as_text=True))))

        exported_customers = [row[2] for row in rows[1:]]
        self.assertIn(
            "'=HYPERLINK('https://example.com')",
            exported_customers,
        )
    def test_top_products_report_rejects_invalid_date(self):
        response = self.client.get("/sales/reports/top-products?start_date=not-a-date")
        self.assertEqual(response.status_code, 400)

    def test_history_caps_page_size(self):
        data = self.client.get("/sales/history?per_page=100000").get_json()
        self.assertEqual(data["per_page"], 100)
