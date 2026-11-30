"""Integration tests: the medicine pages, registered through create_app()."""
import contextlib
import io

from flask import Flask

from app import create_app, seed
from app.medicines import add_medicine, deactivate_medicine, get_medicine, list_medicines
from tests.helpers import DatabaseTestCase



class MedicineViewTestCase(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.app = create_app({
            "TESTING": True,
            "SECRET_KEY": "test-secret"
        })
        self.client = self.app.test_client()

        from app.auth import create_admin_user
        create_admin_user("admin", "correct-password")

        self.client.post("/login", data={
            "username": "admin",
            "password": "correct-password"
        })

    def page(self, url, **kwargs):
        return self.client.get(url, **kwargs).get_data(as_text=True)

    def form(self, **overrides):
        data = {"name": "Panadol", "category": "Painkillers", "price": "25.5",
                "barcode": "", "generic_name": "", "manufacturer": "", "batch_number": "",
                "quantity": "", "reorder_level": "", "expiry_date": "", "description": ""}
        data.update(overrides)
        return data


class AppFactoryTests(MedicineViewTestCase):
    def test_create_app_returns_one_flask_app_with_the_medicines_blueprint(self):
        self.assertIsInstance(self.app, Flask)
        self.assertIn("medicines", self.app.blueprints)

    def test_home_opens_the_dashboard(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 200)
    def test_create_app_builds_the_tables_on_a_fresh_database(self):
        self.assertEqual(self.client.get("/medicines").status_code, 200)


class ListAndSearchPageTests(MedicineViewTestCase):
    def test_empty_state_invites_adding_a_medicine(self):
        html = self.page("/medicines")
        self.assertIn("No medicines yet", html)

    def test_list_shows_active_medicines_only(self):
        add_medicine(self.form(name="Visible", barcode="111"))
        hidden = add_medicine(self.form(name="Hidden"))
        deactivate_medicine(hidden)
        html = self.page("/medicines")
        self.assertIn("Visible", html)
        self.assertIn("111", html)
        self.assertNotIn("Hidden", html)

    def test_search_page_filters_by_name_barcode_and_category(self):
        add_medicine(self.form(name="Panadol", generic_name="Paracetamol", barcode="6221"))
        add_medicine(self.form(name="Augmentin", category="Antibiotics"))
        self.assertNotIn("Augmentin", self.page("/medicines?q=paracetamol"))
        self.assertIn("Panadol", self.page("/medicines?q=paracetamol"))
        self.assertIn("Panadol", self.page("/medicines?q=6221"))
        self.assertIn("Augmentin", self.page("/medicines?q=antibiotics"))
        self.assertNotIn("Panadol", self.page("/medicines?q=antibiotics"))

    def test_search_with_no_results_says_so(self):
        add_medicine(self.form())
        self.assertIn("No medicines match", self.page("/medicines?q=zzz"))

    def test_deactivated_list_shows_only_deactivated_medicines(self):
        add_medicine(self.form(name="Active one"))
        gone = add_medicine(self.form(name="Gone one"))
        deactivate_medicine(gone)
        html = self.page("/medicines?show=inactive")
        self.assertIn("Gone one", html)
        self.assertNotIn("Active one", html)

    def test_unknown_show_value_falls_back_to_active(self):
        add_medicine(self.form(name="Active one"))
        self.assertIn("Active one", self.page("/medicines?show=bogus"))

    def test_names_are_html_escaped(self):
        add_medicine(self.form(name="<script>alert(1)</script>"))
        html = self.page("/medicines")
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)


class CreatePageTests(MedicineViewTestCase):
    def test_form_is_shown(self):
        html = self.page("/medicines/new")
        self.assertIn("Add medicine", html)
        self.assertIn('name="barcode"', html)

    def test_valid_submission_creates_and_redirects_with_a_message(self):
        response = self.client.post("/medicines/new", data=self.form(
            name="Brufen", barcode="777", quantity="5"), follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("Added Brufen", response.get_data(as_text=True))
        self.assertEqual([m["name"] for m in list_medicines()], ["Brufen"])
        self.assertEqual(list_medicines()[0]["quantity"], 5)

    def test_invalid_submission_shows_errors_keeps_input_and_saves_nothing(self):
        response = self.client.post("/medicines/new", data=self.form(
            name="", price="-4", category="Keep me"))
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Name is required", html)
        self.assertIn("Price cannot be negative", html)
        self.assertIn("Keep me", html)
        self.assertEqual(list_medicines(), [])

    def test_duplicate_barcode_shows_a_useful_error(self):
        add_medicine(self.form(name="Original", barcode="555"))
        response = self.client.post("/medicines/new", data=self.form(name="Copy", barcode="555"))
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("already used by", html)
        self.assertIn("Original", html)
        self.assertEqual(len(list_medicines()), 1)


class EditPageTests(MedicineViewTestCase):
    def setUp(self):
        super().setUp()
        self.medicine_id = add_medicine(self.form(
            name="Old name", barcode="111", quantity="9", manufacturer="GSK"))

    def test_form_is_prefilled_and_stock_is_read_only(self):
        html = self.page(f"/medicines/{self.medicine_id}/edit")
        self.assertIn("Old name", html)
        self.assertIn("GSK", html)
        self.assertIn("Stock changes through purchases and sales", html)
        self.assertNotIn('name="quantity"', html)

    def test_valid_edit_saves_and_redirects(self):
        response = self.client.post(f"/medicines/{self.medicine_id}/edit", data=self.form(
            name="New name", barcode="111", price="31"), follow_redirects=True)
        self.assertIn("Saved changes to New name", response.get_data(as_text=True))
        medicine = get_medicine(self.medicine_id)
        self.assertEqual((medicine["name"], medicine["price"]), ("New name", 31.0))
        self.assertEqual(medicine["quantity"], 9)

    def test_posting_a_quantity_does_not_change_stock(self):
        self.client.post(f"/medicines/{self.medicine_id}/edit",
                         data=self.form(name="Old name", barcode="111", quantity="500"))
        self.assertEqual(get_medicine(self.medicine_id)["quantity"], 9)

    def test_invalid_edit_shows_errors_and_keeps_old_data(self):
        response = self.client.post(f"/medicines/{self.medicine_id}/edit",
                                    data=self.form(name="", price="abc", barcode="111"))
        html = response.get_data(as_text=True)
        self.assertEqual(response.status_code, 400)
        self.assertIn("Name is required", html)
        self.assertIn("Price must be a number", html)
        self.assertEqual(get_medicine(self.medicine_id)["name"], "Old name")

    def test_duplicate_barcode_on_edit_shows_an_error(self):
        add_medicine(self.form(name="Other", barcode="222"))
        response = self.client.post(f"/medicines/{self.medicine_id}/edit",
                                    data=self.form(name="Old name", barcode="222"))
        self.assertEqual(response.status_code, 400)
        self.assertIn("already used by", response.get_data(as_text=True))
        self.assertEqual(get_medicine(self.medicine_id)["barcode"], "111")

    def test_unknown_and_deactivated_medicines_return_404(self):
        self.assertEqual(self.client.get("/medicines/999/edit").status_code, 404)
        deactivate_medicine(self.medicine_id)
        self.assertEqual(self.client.get(f"/medicines/{self.medicine_id}/edit").status_code, 404)
        self.assertEqual(self.client.post(f"/medicines/{self.medicine_id}/edit",
                                          data=self.form()).status_code, 404)


class DeactivatePageTests(MedicineViewTestCase):
    def setUp(self):
        super().setUp()
        self.medicine_id = add_medicine(self.form(name="Soon gone"))

    def test_deactivate_hides_the_medicine_but_keeps_the_row(self):
        response = self.client.post(f"/medicines/{self.medicine_id}/deactivate",
                                    follow_redirects=True)
        html = response.get_data(as_text=True)
        self.assertIn("Deactivated Soon gone", html)
        self.assertEqual(list_medicines(), [])
        self.assertIsNotNone(get_medicine(self.medicine_id, include_inactive=True))

    def test_deactivate_requires_post(self):
        self.assertEqual(self.client.get(f"/medicines/{self.medicine_id}/deactivate").status_code, 405)
        self.assertEqual(len(list_medicines()), 1)

    def test_deactivating_twice_or_unknown_returns_404(self):
        self.client.post(f"/medicines/{self.medicine_id}/deactivate")
        self.assertEqual(self.client.post(f"/medicines/{self.medicine_id}/deactivate").status_code, 404)
        self.assertEqual(self.client.post("/medicines/999/deactivate").status_code, 404)

    def test_restore_brings_it_back(self):
        self.client.post(f"/medicines/{self.medicine_id}/deactivate")
        response = self.client.post(f"/medicines/{self.medicine_id}/reactivate",
                                    follow_redirects=True)
        self.assertIn("Restored Soon gone", response.get_data(as_text=True))
        self.assertEqual([m["name"] for m in list_medicines()], ["Soon gone"])

    def test_restoring_an_active_medicine_returns_404(self):
        self.assertEqual(self.client.post(f"/medicines/{self.medicine_id}/reactivate").status_code, 404)


class SeededPagesTests(MedicineViewTestCase):
    def test_pages_work_with_the_shared_seed_data(self):
        with contextlib.redirect_stdout(io.StringIO()):
            seed.seed()
        html = self.page("/medicines")
        self.assertIn("Panadol 500mg", html)
        self.assertIn("10 medicines", html)
        self.assertIn("Zithromax", self.page("/medicines?q=6221000010004"))
