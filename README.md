# Pharmacy Management System
Integrated Flask application for medicine management, inventory alerts, sales & billing, and supplier/purchase management.

## Project status
See the [Project Dashboard](PROJECT_DASHBOARD.md) for current release status, completed checks, and remaining work.

## Requirements
- Python 3.10 or newer
- pip

## Run locally (Windows PowerShell)
Open the project root folder (the folder containing `run.py`) in VS Code, then run:

```powershell
python -m venv .venv
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
$env:FLASK_DEBUG="1"
python run.py
```

Keep that terminal open and visit http://127.0.0.1:5000.

For macOS/Linux, activate the virtual environment with `source .venv/bin/activate` and set `FLASK_DEBUG=1` before running `python run.py`.

## Create or reset the administrator account
Open a second terminal in the same project root, activate the virtual environment, and run:

```powershell
python -m flask --app run.py create-admin
```

Choose a username and password when prompted. Password characters are hidden while typing. Running this command again with an existing username resets that account's password.

## Application modules
| Module | Page |
|---|---|
| Dashboard | `/` |
| Medicine Management | `/medicines` |
| Add medicine | `/medicines/new` |
| Inventory & Alerts | `/inventory` |
| Sales & Billing | `/sales` |
| Supplier & Purchase Management | `/suppliers` |

All module pages require login. Navigation is available from the dashboard and shared module headers.

## Data and stock rules
- SQLite database: `pharmacy.db`; schema files are in `app/sql/` and are initialized automatically.
- Medicines are deactivated, not deleted, so transaction history remains valid.
- Stock changes flow through `adjust_quantity(id, delta, conn=None)`.
- Sales deduct stock in the same transaction as the sale.
- Arrived purchases increase stock; pending purchases increase stock only when marked arrived.
- Sales prices are read from the database, not trusted from browser-submitted totals.

## Tests
Run the automated suite from the project root:

```powershell
python -m pytest -q
```

The tests use temporary databases. Do not delete `pharmacy.db` to run tests.

## Contributors
- **Nada Elzorkany — Authentication & Dashboard 
-  **Shrouk Fareg  — Supplier  & Purchases
-  **Omar Abdellhameed - Database & CI/CD
-  ** Nour Elhabbak - Sales, Billing, and Reports
-  ** Nour Hassan - Inventory & Alerts
