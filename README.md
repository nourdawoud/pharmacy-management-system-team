# Pharmacy Management System
Software Engineering course project.

## Setup

Create and activate a virtual environment:

```bash
python -m venv venv

# Windows PowerShell
venv\\Scripts\\Activate.ps1

# Windows Command Prompt
venv\\Scripts\\activate.bat

# macOS / Linux
source venv/bin/activate
```

Install dependencies and initialize the database with sample medicines:

```bash
pip install -r requirements.txt
python -m app.seed
```

Start the Flask application:

```bash
flask --app app run
```

Open [http://127.0.0.1:5000/inventory](http://127.0.0.1:5000/inventory) to view inventory and alerts.

## Tests

Run the test suite with:

```bash
pytest -q
```

## Project structure

- `app/__init__.py`: Flask application factory and feature registration
- `app/db.py`: SQLite connection and schema initialization
- `app/sql/`: numbered SQL schema files
- `app/medicines.py`: shared medicine lookup and stock adjustment helpers
- `inventory.py`: inventory status logic and `/inventory` blueprint
- `templates/inventory.html`: inventory dashboard
- `tests/`: automated tests

## Branching

Each feature has its own `feature/...` branch and should be submitted as a pull request into `main`. Feature branches must integrate with the shared application factory and database helpers.
