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

    def test_redesigned_pages_render_real_links_and_mobile_navigation(self):
        self.client.post("/login", data={
            "username": "admin", "password": "test-password"
        })
        for path in ("/", "/inventory", "/sales", "/suppliers"):
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            html = response.get_data(as_text=True)
            self.assertNotIn('href="#"', html, path)
            self.assertNotIn('action="#"', html, path)
        dashboard = self.client.get("/").get_data(as_text=True)
        self.assertIn('id="mobile-nav"', dashboard)
        self.assertIn('id="more-btn"', dashboard)
        self.assertIn('id="main-nav"', dashboard)

    def test_login_and_purchase_forms_include_csrf_fields(self):
        login_html = self.client.get("/login").get_data(as_text=True)
        self.assertIn('name="csrf_token"', login_html)
        self.client.post("/login", data={
            "username": "admin", "password": "test-password"
        })
        procurement_html = self.client.get("/suppliers").get_data(as_text=True)
        self.assertIn('name="csrf_token"', procurement_html)
        self.assertIn('action="/suppliers/add"', procurement_html)

# CI verification trigger for the integrated UI route and context changes.
