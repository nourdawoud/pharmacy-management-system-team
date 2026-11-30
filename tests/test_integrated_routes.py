"""Smoke tests for integrated module routes and dashboard navigation."""
from app import create_app
from app.auth import create_admin_user
from tests.helpers import DatabaseTestCase


class IntegratedRoutesTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app = create_app({"TESTING": True, "SECRET_KEY": "test-secret"})
        self.client = self.app.test_client()
        create_admin_user("admin", "test-password")

    def test_all_module_routes_are_registered(self):
        rules = {rule.rule for rule in self.app.url_map.iter_rules()}
        expected = {
            "/", "/login", "/logout", "/medicines", "/medicines/new",
            "/inventory", "/sales", "/sales/checkout", "/suppliers",
        }
        self.assertTrue(expected.issubset(rules), expected - rules)

    def test_dashboard_contains_module_navigation_after_login(self):
        response = self.client.post(
            "/login",
            data={"username": "admin", "password": "test-password"},
            follow_redirects=True,
        )
        self.assertEqual(response.status_code, 200)
        for label in (
            b"Dashboard", b"Medicines", b"Inventory & Alerts",
            b"Sales & Billing", b"Suppliers & Purchases",
        ):
            self.assertIn(label, response.data)

    def test_module_pages_require_login(self):
        for path in ("/medicines", "/inventory", "/sales", "/suppliers"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 302, path)
            self.assertIn("/login", response.headers["Location"])
