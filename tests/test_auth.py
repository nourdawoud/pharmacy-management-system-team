"""Authentication and dashboard integration tests."""
from datetime import date, timedelta

from app import create_app, db
from app.auth import create_admin_user
from app.medicines import add_medicine
from tests.helpers import DatabaseTestCase


class AuthDashboardTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
        self.client = self.app.test_client()
        create_admin_user("admin", "correct-password")

    def test_dashboard_requires_login(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        self.assertIn("/login", response.headers["Location"])

    def test_login_rejects_wrong_password(self):
        response = self.client.post("/login", data={
            "username": "admin", "password": "wrong-password"
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Invalid username or password", response.data)

    def test_login_and_dashboard_show_separate_expiry_counts(self):
        today = date.today()
        add_medicine({"name": "Expired", "category": "Test", "price": "10",
                      "expiry_date": (today - timedelta(days=1)).isoformat()})
        add_medicine({"name": "Expires Today", "category": "Test", "price": "10",
                      "expiry_date": today.isoformat()})
        add_medicine({"name": "Expires Soon", "category": "Test", "price": "10",
                      "expiry_date": (today + timedelta(days=30)).isoformat()})
        add_medicine({"name": "Expires Later", "category": "Test", "price": "10",
                      "expiry_date": (today + timedelta(days=31)).isoformat()})
        add_medicine({"name": "No Expiry", "category": "Test", "price": "10"})

        response = self.client.post("/login", data={
            "username": "admin", "password": "correct-password"
        }, follow_redirects=True)

        self.assertEqual(response.status_code, 200)
        html = response.get_data(as_text=True)
        self.assertRegex(html, r"Expired Medicines</h6>\s*<h2[^>]*>1</h2>")
        self.assertRegex(html, r"Expiring Soon</h6>\s*<h2[^>]*>2</h2>")


    def test_dashboard_counts_sales_by_cairo_local_day_at_utc_midnight_boundary(self):
        from datetime import datetime, timedelta, timezone
        from app.time_utils import local_day_utc_bounds, pharmacy_today

        today = pharmacy_today()
        start, end = local_day_utc_bounds(today)
        start_dt = datetime.strptime(start, "%Y-%m-%d %H:%M:%S")
        before_start = (start_dt - timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")
        inside_day = (start_dt + timedelta(seconds=1)).strftime("%Y-%m-%d %H:%M:%S")

        conn = db.get_connection()
        try:
            user_id = conn.execute(
                "SELECT id FROM users WHERE username = ?", ("admin",)
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO sales (sale_date, user_id, total) VALUES (?, ?, ?)",
                (before_start, user_id, 40.0),
            )
            conn.execute(
                "INSERT INTO sales (sale_date, user_id, total) VALUES (?, ?, ?)",
                (inside_day, user_id, 125.5),
            )
            conn.commit()
        finally:
            conn.close()

        with self.client.session_transaction() as session:
            session["user_id"] = user_id
            session["username"] = "admin"
            session["role"] = "admin"

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"125.50 EGP", response.data)
        self.assertNotIn(b"165.50 EGP", response.data)

    def test_dashboard_daily_sales_uses_sale_date_column(self):
        today = date.today().isoformat()
        conn = db.get_connection()
        try:
            user_id = conn.execute(
                "SELECT id FROM users WHERE username = ?", ("admin",)
            ).fetchone()["id"]
            conn.execute(
                "INSERT INTO sales (sale_date, user_id, total) VALUES (?, ?, ?)",
                (today, user_id, 125.50),
            )
            conn.commit()
        finally:
            conn.close()

        conn = db.get_connection()
        try:
            user_id = conn.execute(
                "SELECT id FROM users WHERE username = ?", ("admin",)
            ).fetchone()["id"]
        finally:
            conn.close()

        with self.client.session_transaction() as session:
            session["user_id"] = user_id
            session["username"] = "admin"
            session["role"] = "admin"

        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"125.50 EGP", response.data)
