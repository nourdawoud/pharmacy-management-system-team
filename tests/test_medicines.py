"""Tests for the medicine service layer: create, list, search, edit, deactivate,
validation, unique barcodes, and the shared stock helpers."""
import contextlib
import io
import unittest

from app import seed
from app.medicines import (
    InsufficientStockError,
    MedicineNotFoundError,
    ValidationError,
    add_medicine,
    adjust_quantity,
    deactivate_medicine,
    get_medicine,
    get_medicine_by_barcode,
    list_medicines,
    reactivate_medicine,
    search_medicines,
    update_medicine,
)
from tests.helpers import DatabaseTestCase


class CreateMedicineTests(DatabaseTestCase):
    def test_minimal_medicine_gets_defaults(self):
        medicine = get_medicine(add_medicine(self.valid()))
        self.assertEqual(medicine["name"], "Panadol")
        self.assertEqual(medicine["price"], 25.5)
        self.assertEqual(medicine["quantity"], 0)
        self.assertEqual(medicine["reorder_level"], 10)
        self.assertEqual(medicine["is_active"], 1)
        self.assertIsNone(medicine["barcode"])

    def test_values_are_trimmed_and_normalised(self):
        medicine = get_medicine(add_medicine(self.valid(
            name="  Brufen 400  ", category=" Pain ", price="12.349",
            expiry_date="2027-1-5", barcode=" ab-12 ", generic_name="  ",
            quantity="7", reorder_level="3")))
        self.assertEqual(medicine["name"], "Brufen 400")
        self.assertEqual(medicine["category"], "Pain")
        self.assertEqual(medicine["price"], 12.35)
        self.assertEqual(medicine["expiry_date"], "2027-01-05")
        self.assertEqual(medicine["barcode"], "ab-12")
        self.assertIsNone(medicine["generic_name"])
        self.assertEqual((medicine["quantity"], medicine["reorder_level"]), (7, 3))

    def test_past_expiry_date_is_allowed(self):
        medicine = get_medicine(add_medicine(self.valid(expiry_date="2020-01-01")))
        self.assertEqual(medicine["expiry_date"], "2020-01-01")

    def test_each_required_field_is_enforced(self):
        for field in ("name", "category", "price"):
            with self.subTest(field=field):
                data = self.valid()
                del data[field]
                with self.assertRaises(ValidationError) as ctx:
                    add_medicine(data)
                self.assertIn(field, ctx.exception.errors)
                data[field] = "   "
                with self.assertRaises(ValidationError) as ctx:
                    add_medicine(data)
                self.assertIn(field, ctx.exception.errors)

    def test_all_problems_are_reported_together(self):
        with self.assertRaises(ValidationError) as ctx:
            add_medicine({"name": "", "category": "", "price": "-1", "quantity": "x"})
        self.assertEqual(set(ctx.exception.errors), {"name", "category", "price", "quantity"})

    def test_invalid_prices(self):
        for bad in ("-1", "abc", "", "nan", "inf", "1e3", "2,5", "9999999"):
            with self.subTest(price=bad), self.assertRaises(ValidationError) as ctx:
                add_medicine(self.valid(price=bad))
            self.assertIn("price", ctx.exception.errors)

    def test_zero_price_is_allowed(self):
        self.assertEqual(get_medicine(add_medicine(self.valid(price="0")))["price"], 0.0)

    def test_invalid_quantity_and_reorder_level(self):
        for field in ("quantity", "reorder_level"):
            for bad in ("-5", "2.5", "1_0", "abc", "99999999999"):
                with self.subTest(field=field, value=bad), self.assertRaises(ValidationError) as ctx:
                    add_medicine(self.valid(**{field: bad}))
                self.assertIn(field, ctx.exception.errors)

    def test_zero_quantity_and_reorder_level_are_allowed(self):
        medicine = get_medicine(add_medicine(self.valid(quantity="0", reorder_level="0")))
        self.assertEqual((medicine["quantity"], medicine["reorder_level"]), (0, 0))

    def test_invalid_expiry_dates(self):
        for bad in ("31/12/2027", "2027-02-30", "tomorrow", "20271231", "2027-13-01"):
            with self.subTest(expiry=bad), self.assertRaises(ValidationError) as ctx:
                add_medicine(self.valid(expiry_date=bad))
            self.assertIn("expiry_date", ctx.exception.errors)

    def test_invalid_barcode_format(self):
        for bad in ("12 34", "ab/cd", "x" * 33, "123;DROP"):
            with self.subTest(barcode=bad), self.assertRaises(ValidationError) as ctx:
                add_medicine(self.valid(barcode=bad))
            self.assertIn("barcode", ctx.exception.errors)

    def test_text_length_limits(self):
        with self.assertRaises(ValidationError) as ctx:
            add_medicine(self.valid(name="x" * 201, description="y" * 1001))
        self.assertEqual(set(ctx.exception.errors), {"name", "description"})

    def test_invalid_data_is_not_saved(self):
        with self.assertRaises(ValidationError):
            add_medicine(self.valid(price="-1"))
        self.assertEqual(list_medicines(status="all"), [])


class UniqueBarcodeTests(DatabaseTestCase):
    def test_duplicate_barcode_is_rejected_with_a_useful_message(self):
        add_medicine(self.valid(name="Panadol", barcode="123"))
        with self.assertRaises(ValidationError) as ctx:
            add_medicine(self.valid(name="Other", barcode="123"))
        self.assertIn("123", ctx.exception.errors["barcode"])
        self.assertIn("Panadol", ctx.exception.errors["barcode"])
        self.assertEqual(len(list_medicines()), 1)

    def test_barcode_of_a_deactivated_medicine_stays_reserved(self):
        old = add_medicine(self.valid(name="Old", barcode="123"))
        deactivate_medicine(old)
        with self.assertRaises(ValidationError) as ctx:
            add_medicine(self.valid(name="New", barcode="123"))
        self.assertIn("deactivated", ctx.exception.errors["barcode"])

    def test_blank_barcodes_are_stored_as_null_and_never_clash(self):
        first = add_medicine(self.valid(name="A", barcode=""))
        second = add_medicine(self.valid(name="B", barcode="   "))
        third = add_medicine(self.valid(name="C"))
        for medicine_id in (first, second, third):
            self.assertIsNone(get_medicine(medicine_id)["barcode"])

    def test_barcode_lookup_is_exact_and_ignores_inactive(self):
        medicine_id = add_medicine(self.valid(barcode="6221000010001"))
        self.assertEqual(get_medicine_by_barcode(" 6221000010001 ")["id"], medicine_id)
        self.assertIsNone(get_medicine_by_barcode("622100001000"))
        self.assertIsNone(get_medicine_by_barcode(""))
        self.assertIsNone(get_medicine_by_barcode(None))
        deactivate_medicine(medicine_id)
        self.assertIsNone(get_medicine_by_barcode("6221000010001"))


class ListMedicineTests(DatabaseTestCase):
    def test_list_is_ordered_by_name_ignoring_case(self):
        for name in ("zinc", "Aspirin", "brufen"):
            add_medicine(self.valid(name=name))
        self.assertEqual([m["name"] for m in list_medicines()], ["Aspirin", "brufen", "zinc"])

    def test_same_name_is_ordered_by_id(self):
        first = add_medicine(self.valid(name="Same"))
        second = add_medicine(self.valid(name="Same"))
        self.assertEqual([m["id"] for m in list_medicines()], [first, second])

    def test_inactive_medicines_do_not_appear_in_normal_lists(self):
        keep = add_medicine(self.valid(name="Keep"))
        hide = add_medicine(self.valid(name="Hide"))
        deactivate_medicine(hide)
        self.assertEqual([m["id"] for m in list_medicines()], [keep])
        self.assertIsNone(get_medicine(hide))
        self.assertEqual(get_medicine(hide, include_inactive=True)["name"], "Hide")
        self.assertEqual([m["id"] for m in list_medicines(status="inactive")], [hide])
        self.assertEqual({m["id"] for m in list_medicines(status="all")}, {keep, hide})

    def test_unknown_status_is_rejected(self):
        with self.assertRaises(ValueError):
            list_medicines(status="everything")


class SearchMedicineTests(DatabaseTestCase):
    def setUp(self):
        super().setUp()
        self.panadol = add_medicine(self.valid(
            name="Panadol 500mg", generic_name="Paracetamol", category="Painkillers",
            barcode="6221000010001"))
        self.brufen = add_medicine(self.valid(
            name="Brufen 400mg", generic_name="Ibuprofen", category="Painkillers",
            barcode="6221000010002"))
        self.augmentin = add_medicine(self.valid(
            name="Augmentin 1g", generic_name="Amoxicillin", category="Antibiotics"))

    def ids(self, query, **kwargs):
        return [m["id"] for m in search_medicines(query, **kwargs)]

    def test_search_by_name_is_partial_and_case_insensitive(self):
        self.assertEqual(self.ids("PANA"), [self.panadol])

    def test_search_by_generic_name(self):
        self.assertEqual(self.ids("ibupro"), [self.brufen])

    def test_search_by_category(self):
        self.assertEqual(self.ids("painkill"), [self.brufen, self.panadol])
        self.assertEqual(self.ids("antibio"), [self.augmentin])

    def test_search_by_barcode_partial_and_exact(self):
        self.assertEqual(self.ids("6221000010002"), [self.brufen])
        self.assertEqual(self.ids("62210000100"), [self.brufen, self.panadol])

    def test_exact_barcode_match_comes_first(self):
        exact = add_medicine(self.valid(name="Zeta", barcode="123"))
        add_medicine(self.valid(name="Alpha", barcode="1234"))
        self.assertEqual(self.ids("123")[0], exact)

    def test_empty_query_returns_everything_active(self):
        self.assertEqual(len(search_medicines("")), 3)
        self.assertEqual(len(search_medicines("   ")), 3)
        self.assertEqual(len(search_medicines(None)), 3)

    def test_no_match_returns_empty_list(self):
        self.assertEqual(search_medicines("nothing like this"), [])

    def test_inactive_medicines_are_not_found(self):
        deactivate_medicine(self.panadol)
        self.assertEqual(self.ids("panadol"), [])
        self.assertEqual(self.ids("panadol", status="inactive"), [self.panadol])

    def test_wildcards_in_the_query_are_literal(self):
        self.assertEqual(self.ids("%"), [])
        self.assertEqual(self.ids("_"), [])
        add_medicine(self.valid(name="100% Pure Water"))
        self.assertEqual(len(search_medicines("100%")), 1)

    def test_sql_injection_text_is_just_text(self):
        self.assertEqual(search_medicines("'; DROP TABLE medicines; --"), [])
        self.assertEqual(search_medicines("' OR '1'='1"), [])
        self.assertEqual(len(list_medicines()), 3)


class EditMedicineTests(DatabaseTestCase):
    def test_update_changes_fields_and_updated_at(self):
        medicine_id = add_medicine(self.valid(barcode="111", quantity="5"))
        self.run_sql("UPDATE medicines SET updated_at = '2000-01-01 00:00:00' WHERE id = ?",
                     (medicine_id,))
        update_medicine(medicine_id, {
            "name": "Panadol Extra", "category": "Pain", "price": "30",
            "reorder_level": "4", "expiry_date": "2028-06-30", "barcode": "222",
            "generic_name": "Paracetamol", "manufacturer": "GSK", "batch_number": "B9",
            "description": "New description"})
        medicine = get_medicine(medicine_id)
        self.assertEqual(medicine["name"], "Panadol Extra")
        self.assertEqual(medicine["price"], 30.0)
        self.assertEqual(medicine["barcode"], "222")
        self.assertEqual(medicine["expiry_date"], "2028-06-30")
        self.assertEqual(medicine["reorder_level"], 4)
        self.assertNotEqual(medicine["updated_at"], "2000-01-01 00:00:00")

    def test_partial_update_keeps_other_fields(self):
        medicine_id = add_medicine(self.valid(barcode="111", manufacturer="GSK"))
        update_medicine(medicine_id, {"price": "99"})
        medicine = get_medicine(medicine_id)
        self.assertEqual(medicine["price"], 99.0)
        self.assertEqual(medicine["name"], "Panadol")
        self.assertEqual(medicine["barcode"], "111")
        self.assertEqual(medicine["manufacturer"], "GSK")

    def test_quantity_cannot_be_changed_by_editing(self):
        medicine_id = add_medicine(self.valid(quantity="5"))
        update_medicine(medicine_id, {"quantity": "999", "is_active": "0", "id": "77"})
        medicine = get_medicine(medicine_id)
        self.assertEqual(medicine["quantity"], 5)
        self.assertEqual(medicine["is_active"], 1)
        self.assertEqual(medicine["id"], medicine_id)

    def test_editing_never_touches_stock_set_by_adjust_quantity(self):
        medicine_id = add_medicine(self.valid(quantity="5"))
        adjust_quantity(medicine_id, 10)
        update_medicine(medicine_id, {"name": "Renamed"})
        self.assertEqual(get_medicine(medicine_id)["quantity"], 15)

    def test_blank_barcode_clears_it(self):
        medicine_id = add_medicine(self.valid(barcode="111"))
        update_medicine(medicine_id, {"barcode": ""})
        self.assertIsNone(get_medicine(medicine_id)["barcode"])

    def test_keeping_own_barcode_is_not_a_duplicate(self):
        medicine_id = add_medicine(self.valid(barcode="111"))
        update_medicine(medicine_id, {"barcode": "111", "price": "40"})
        self.assertEqual(get_medicine(medicine_id)["price"], 40.0)

    def test_duplicate_barcode_on_edit_is_rejected(self):
        add_medicine(self.valid(name="First", barcode="111"))
        second = add_medicine(self.valid(name="Second", barcode="222"))
        with self.assertRaises(ValidationError) as ctx:
            update_medicine(second, {"barcode": "111"})
        self.assertIn("First", ctx.exception.errors["barcode"])
        self.assertEqual(get_medicine(second)["barcode"], "222")

    def test_invalid_values_on_edit_change_nothing(self):
        medicine_id = add_medicine(self.valid())
        with self.assertRaises(ValidationError) as ctx:
            update_medicine(medicine_id, {"name": "", "price": "-3", "expiry_date": "nope"})
        self.assertEqual(set(ctx.exception.errors), {"name", "price", "expiry_date"})
        medicine = get_medicine(medicine_id)
        self.assertEqual((medicine["name"], medicine["price"]), ("Panadol", 25.5))

    def test_cannot_edit_unknown_or_deactivated_medicine(self):
        with self.assertRaises(MedicineNotFoundError):
            update_medicine(999, {"name": "X"})
        medicine_id = add_medicine(self.valid())
        deactivate_medicine(medicine_id)
        with self.assertRaises(MedicineNotFoundError):
            update_medicine(medicine_id, {"name": "X"})


class DeactivateMedicineTests(DatabaseTestCase):
    def test_deactivate_keeps_the_row_and_hides_it(self):
        medicine_id = add_medicine(self.valid())
        deactivate_medicine(medicine_id)
        self.assertEqual(list_medicines(), [])
        rows = self.run_sql(
            "SELECT is_active FROM medicines WHERE id = ?",
            (medicine_id,)
        )
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["is_active"], 0)

    def test_history_that_references_the_medicine_stays_valid(self):
        from app.db import get_connection

        medicine_id = add_medicine(self.valid(name="Sold once"))

        conn = get_connection()
        try:
            sale_id = conn.execute(
                "INSERT INTO sales (total) VALUES (?)",
                (25.5,)
            ).lastrowid

            conn.execute(
                """INSERT INTO sale_items
                   (sale_id, medicine_id, quantity, unit_price, line_total)
                   VALUES (?, ?, ?, ?, ?)""",
                (sale_id, medicine_id, 1, 25.5, 25.5)
            )
            conn.commit()
        finally:
            conn.close()

        deactivate_medicine(medicine_id)

        rows = self.run_sql(
            "SELECT m.name FROM sale_items s "
            "JOIN medicines m ON m.id = s.medicine_id"
        )

        self.assertEqual([row["name"] for row in rows], ["Sold once"])
    def test_deactivate_twice_or_unknown_raises(self):
        medicine_id = add_medicine(self.valid())
        deactivate_medicine(medicine_id)
        with self.assertRaises(MedicineNotFoundError):
            deactivate_medicine(medicine_id)
        with self.assertRaises(MedicineNotFoundError):
            deactivate_medicine(999)

    def test_reactivate_restores_the_medicine(self):
        medicine_id = add_medicine(self.valid())
        deactivate_medicine(medicine_id)
        reactivate_medicine(medicine_id)
        self.assertEqual([m["id"] for m in list_medicines()], [medicine_id])

    def test_reactivating_an_active_medicine_raises(self):
        medicine_id = add_medicine(self.valid())
        with self.assertRaises(MedicineNotFoundError):
            reactivate_medicine(medicine_id)

    def test_stock_cannot_change_on_a_deactivated_medicine(self):
        medicine_id = add_medicine(self.valid(quantity="5"))
        deactivate_medicine(medicine_id)
        with self.assertRaises(MedicineNotFoundError):
            adjust_quantity(medicine_id, 1)
class StockHelperTests(DatabaseTestCase):
    def test_add_and_remove_stock(self):
        medicine_id = add_medicine(self.valid(quantity="10"))
        self.assertEqual(adjust_quantity(medicine_id, 5), 15)
        self.assertEqual(adjust_quantity(medicine_id, -15), 0)

    def test_cannot_go_below_zero(self):
        medicine_id = add_medicine(self.valid(quantity="3"))
        with self.assertRaises(InsufficientStockError):
            adjust_quantity(medicine_id, -4)
        self.assertEqual(get_medicine(medicine_id)["quantity"], 3)

    def test_unknown_medicine_and_bad_delta(self):
        with self.assertRaises(MedicineNotFoundError):
            adjust_quantity(999, 1)
        medicine_id = add_medicine(self.valid())
        for bad in (0, 1.5, True, "2"):
            with self.subTest(delta=bad), self.assertRaises(ValueError):
                adjust_quantity(medicine_id, bad)

    def test_caller_transaction_is_respected(self):
        from app.db import get_connection
        medicine_id = add_medicine(self.valid(quantity="10"))
        conn = get_connection()
        try:
            adjust_quantity(medicine_id, -4, conn=conn)
            conn.rollback()
        finally:
            conn.close()
        self.assertEqual(get_medicine(medicine_id)["quantity"], 10)


class SeededDatabaseIntegrationTests(DatabaseTestCase):
    """The service layer against the real schema plus the shared seed data."""

    def setUp(self):
        super().setUp()
        with contextlib.redirect_stdout(io.StringIO()):
            seed.seed()

    def test_seed_data_is_listed_in_order(self):
        names = [m["name"] for m in list_medicines()]
        self.assertEqual(len(names), 10)
        self.assertEqual(names, sorted(names, key=str.lower))

    def test_search_finds_seeded_medicines(self):
        self.assertEqual(
            [m["name"] for m in search_medicines("paracetamol")],
            ["Panadol 500mg"]
        )
        self.assertEqual(
            search_medicines("6221000010004")[0]["name"],
            "Zithromax 500mg"
        )
        self.assertEqual(
            {m["category"] for m in search_medicines("antibiotics")},
            {"Antibiotics"}
        )

    def test_seeded_barcode_cannot_be_reused(self):
        with self.assertRaises(ValidationError):
            add_medicine(self.valid(barcode="6221000010001"))

    def test_deactivating_a_seeded_medicine_hides_it_everywhere(self):
        medicine = search_medicines("Panadol")[0]
        deactivate_medicine(medicine["id"])
        self.assertEqual(search_medicines("Panadol"), [])
        self.assertEqual(len(list_medicines()), 9)
        self.assertEqual(len(list_medicines(status="all")), 10)
