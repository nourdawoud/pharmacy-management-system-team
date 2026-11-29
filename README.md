# Pharmacy Management System
Software Engineering course project.

## Setup
```bash
python -m venv venv
venv\Scripts\activate        # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python -m app.seed           # creates pharmacy.db with sample data
flask --app app run
```
Open http://127.0.0.1:5000/medicines

If you pulled a schema change, delete `pharmacy.db` and run `python -m app.seed` again.

## Project structure
- `app/__init__.py`: `create_app()`, the only Flask app. Each feature adds one `register_blueprint` line here.
- `app/db.py`: SQLite connection and `init_db()`, which runs every numbered file in `app/sql/`
- `app/sql/`: one numbered SQL file per module (`01_medicines.sql`, `02_...`)
- `app/medicines.py`: medicine logic: `add_medicine`, `list_medicines`, `search_medicines`, `update_medicine`, `deactivate_medicine`, `reactivate_medicine`, `get_medicine`, `get_medicine_by_barcode`, `adjust_quantity`
- `app/medicine_views.py` and `app/templates/medicines/`: the medicine pages
- `tests/`: automated tests

## Medicine pages
| URL | What it does |
|---|---|
| `/medicines` | Active medicines. `?q=` searches name, generic name, barcode and category. `?show=inactive` lists deactivated ones. |
| `/medicines/new` | Add a medicine |
| `/medicines/<id>/edit` | Edit a medicine (stock is read-only) |

## Rules for every module
- **Never delete medicines.** They are deactivated (`is_active = 0`) so purchase and sales history stays valid. Filter `is_active = 1` in every query on `medicines`.
- **Change stock only through `adjust_quantity(id, delta, conn=None)`**: positive for purchases, negative for sales. Editing a medicine never changes quantity.
- Use `reorder_level` for the low-stock threshold.
- Barcodes are unique and optional. Store a missing barcode as `NULL`, never an empty string.
- Add your tables as new numbered files in `app/sql/`. Register your blueprint in `create_app()`.

## Tests
```bash
python -m unittest discover -v
```
Tests use a temporary database, never `pharmacy.db`. `python -m pytest` also works.

## Branching
Each feature has its own `feature/...` branch and opens a PR into `main`.
