# Pharmacy Management System
Software Engineering course project.

## Setup
```bash
python -m venv venv
venv\Scripts\activate        # Mac/Linux: source venv/bin/activate
pip install -r requirements.txt
python -m app.seed           # creates pharmacy.db with sample data
```

## Project structure
- `app/db.py`: SQLite connection and `init_db()`
- `app/sql/`: one numbered SQL file per module (`01_medicines.sql`, `02_...`)
- `app/medicines.py`: `get_medicine`, `adjust_quantity`

## Branching
Each feature has its own `feature/...` branch and opens a PR into `main`.