# Pharmacy Management System — Technical Documentation

**Status:** Implementation-based draft, version 0.1. This document describes repository behavior observed in the current source; it does not represent unimplemented proposals as existing features.

## 1. Purpose and scope

A Flask web application for pharmacy medicine catalog management, inventory and expiry visibility, sales and billing, and supplier/purchase management.

## 2. Technology stack

- Python and Flask (application factory and Blueprints)
- Jinja server-rendered HTML templates
- SQLite persistence
- pytest automated tests
- GitHub Actions test workflow

## 3. Functional requirements

| ID | Requirement | Current implementation evidence |
|---|---|---|
| FR-01 | Authenticate users with username and password. | Password hashes verified in app/auth.py. |
| FR-02 | Protect application pages from unauthenticated access. | login_required decorator redirects to login. |
| FR-03 | Configure an administrator account from the CLI. | create-admin Flask CLI command. |
| FR-04 | Show dashboard totals, low-stock items, expiry counts, and daily sales. | Dashboard route queries SQLite. |
| FR-05 | List, search, create, edit, deactivate, and reactivate medicines. | app/medicine_views.py and medicine service. |
| FR-06 | Group inventory by low stock, expired, and expiring soon. | inventory.py status helper. |
| FR-07 | Create sales from medicine IDs and quantities. | POST /sales/checkout. |
| FR-08 | Reject invalid sales and insufficient stock. | Checkout catches validation and stock exceptions. |
| FR-09 | Display a sale receipt in HTML or plain text. | GET /sales/<sale_id>/receipt; text format query option. |
| FR-10 | Add and list suppliers. | SupplierPurchaseManager and supplier routes. |
| FR-11 | Record purchases and view purchase history. | Supplier/purchase manager. |
| FR-12 | Increase stock when a purchase arrives. | Pending purchases do not increase stock; arrival updates it. |

## 4. Business rules

1. Active medicines are used for active catalog and inventory views.
2. Low stock means quantity is less than or equal to reorder level.
3. An expiry date before today is expired.
4. Expiry dates from today through the configured near-expiry limit are expiring soon; inventory helper defaults to 30 days.
5. Medicine records are deactivated rather than deleted to preserve transaction history.
6. Sale creation and stock deduction occur in the same transaction.
7. Sale prices are read from the database, not trusted from browser-submitted totals.
8. Pending purchases do not increase stock; marking them arrived does.

## 5. Architecture

The app factory in app/__init__.py initializes the database, registers authentication, medicine, inventory, sales, and supplier Blueprints, and registers the administrator CLI command. app/db.py opens SQLite connections, enables foreign keys, and executes SQL files from app/sql/.

### Component diagram

```mermaid
flowchart TD
    Browser[Browser] --> Flask[Flask application]
    Flask --> Auth[Authentication Blueprint]
    Flask --> Medicines[Medicine Blueprint]
    Flask --> Inventory[Inventory Blueprint]
    Flask --> Sales[Sales Blueprint]
    Flask --> Suppliers[Supplier and purchase Blueprint]
    Auth --> DB[(SQLite)]
    Medicines --> MedicineService[Medicine service]
    MedicineService --> DB
    Inventory --> InventoryLogic[Inventory status helper]
    InventoryLogic --> DB
    Sales --> SalesService[Sales service]
    SalesService --> DB
    Suppliers --> PurchaseService[SupplierPurchaseManager]
    PurchaseService --> DB
    Flask --> Templates[Jinja templates]
```

### Sale checkout sequence

```mermaid
sequenceDiagram
    actor Staff
    participant Browser
    participant Route as Sales route
    participant Service as Sales service
    participant DB as SQLite
    Staff->>Browser: Select medicines and quantities
    Browser->>Route: POST /sales/checkout
    Route->>Route: Validate submitted IDs and quantities
    Route->>Service: create_sale(items, user_id)
    Service->>DB: Persist sale and deduct stock transactionally
    Service-->>Route: Sale ID
    Route-->>Browser: Redirect to receipt
```

### Conceptual domain relationships

This is a responsibility-level diagram inferred from route/service interfaces. Verify exact columns, foreign keys, and cardinalities against all SQL files before using it as a formal ERD.

```mermaid
classDiagram
    class User {
      username
      password_hash
      role
    }
    class Medicine {
      name
      category
      price
      quantity
      reorder_level
      expiry_date
      is_active
    }
    class Sale {
      sale_date
      total
      user_id
    }
    class Supplier
    class Purchase
    User --> Sale : records
    Sale --> Medicine : references sale items
    Supplier --> Purchase : supplies
    Purchase --> Medicine : replenishes
```

## 6. Security and configuration

- Passwords are hashed with Werkzeug utilities.
- Protected pages use a shared session-based login decorator.
- Production startup requires SECRET_KEY; development fallback is restricted to testing/development.
- SQLite connections enable foreign-key enforcement.
- Do not commit real credentials or secrets.

## 7. Testing strategy

Run the suite from the repository root:

```bash
python -m pytest -q
```

GitHub Actions in .github/workflows/tests.yml installs requirements on Ubuntu with Python 3.12 and runs pytest for pushes to main and pull requests targeting main.

Coverage should include:
- Authentication: valid/invalid login, logout, protected routes.
- Dashboard: counts, daily sales, navigation labels.
- Medicines: create, search, edit, deactivate/reactivate, invalid inputs.
- Inventory: reorder threshold, expired, expiring today, near-expiry, later expiry, no expiry.
- Sales: valid checkout, invalid inputs, insufficient stock, stock deduction, receipt.
- Suppliers/purchases: supplier creation, pending purchase, arrival, stock increase.
- Data integrity: transaction consistency and server-side price calculation.

Manual smoke test:
- [ ] Start app using README instructions.
- [ ] Verify protected pages redirect to login.
- [ ] Sign in with a locally configured admin account.
- [ ] Create, edit, deactivate, and reactivate a medicine.
- [ ] Verify inventory and expiry alerts.
- [ ] Complete a sale; verify receipt and stock deduction.
- [ ] Attempt insufficient-stock sale; verify rejection.
- [ ] Record a pending purchase; verify stock does not change.
- [ ] Mark purchase arrived; verify stock increases once.
- [ ] Sign out and verify access is protected.

## 8. Known constraints and items requiring confirmation

- The repository documents SQLite; production database hosting, backups, and concurrency strategy remain deployment decisions.
- A live deployment URL has not been confirmed.
- A complete role/permission matrix is not established by the inspected code.
- Receipt styling supports browser print preview; silent/direct thermal printing is not established.
- Barcode scanning, customer management, returns/refunds, tax configuration, multi-branch support, and online payments are not confirmed as implemented.
- A formal ERD must be checked against every SQL schema/migration file before final submission.

## 9. Deployment readiness

The existing workflow tests the application; it does not deploy it. A hosting provider, production database strategy, environment secrets, deployment workflow, and verified live URL are still required.
