# Pharmacy Management System
Software Engineering course project.

## Setup
```bash
python -m venv venv
venv\\Scripts\\activate        # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python -m app.seed           # creates pharmacy.db with sample data
flask --app app run
```

Open `http://127.0.0.1:5000/inventory` to view inventory and alerts.

## Project structure
- `app/__init__.py`: Flask application factory and feature registration
- `app/db.py`: SQLite connection and `init_db()`
- `app/sql/`: numbered SQL files for the shared schema
- `app/medicines.py`: shared medicine lookup and stock adjustment helpers
- `inventory.py`: inventory status logic and `/inventory` blueprint
- `templates/inventory.html`: inventory dashboard

## Inventory tests
```bash
pytest -q tests/test_inventory.py
```

## Branching
Each feature has its own `feature/...` branch and opens a PR into `main`.
