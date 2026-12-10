# Software Requirements Specification

**Project:** Pharmacy Management System  
**Version:** 1.0 draft  
**Basis:** Current implementation and SQL schema on `main`.

## 1. Introduction

### 1.1 Purpose
This SRS records the requirements evidenced by the current Pharmacy Management System implementation. It is intended for team review and instructor discussion.

### 1.2 Scope
The system is a Flask web application for maintaining medicine records, monitoring stock and expiry, recording sales and receipts, and managing suppliers and purchases.

### 1.3 Intended users
- Pharmacy administrator or authenticated staff user.
- Project maintainers who configure, test, and deploy the application.

The current schema includes a `role` field on users, defaulting to `admin`. A complete role-based permissions matrix is not established by the inspected routes and must be agreed separately.

## 2. Overall description

### 2.1 Product perspective
The application uses Flask, Jinja templates, and SQLite. It is started locally with `python run.py`. Database schema creation is handled by SQL files in `app/sql/`.

### 2.2 Product functions
- Authenticate users and protect application pages.
- Create and manage medicine records.
- Search the active/inactive medicine catalog.
- Show low-stock, expired, and expiring-soon inventory.
- Record sales, deduct stock, and display receipts.
- Maintain supplier records.
- Record medicine purchases and update stock when deliveries arrive.
- Display dashboard summaries.

### 2.3 Operating environment
- Python runtime and Flask dependencies.
- SQLite database file.
- Modern browser with HTML/CSS/JavaScript support.
- Current automated CI uses Ubuntu and Python 3.12.

### 2.4 Constraints
- Current persistence is SQLite.
- Production requires a configured `SECRET_KEY`.
- Current CI workflow runs tests; it does not deploy the application.
- Direct silent thermal printing is not evidenced; receipt printing uses browser capabilities.

## 3. Specific functional requirements

| ID | Requirement | Priority |
|---|---|---|
| FR-01 | The system shall allow a user to log in using a username and password. | Must |
| FR-02 | The system shall store password hashes rather than plaintext passwords. | Must |
| FR-03 | The system shall redirect unauthenticated users away from protected pages. | Must |
| FR-04 | The system shall provide a CLI command to create or update an administrator account. | Must |
| FR-05 | The system shall create medicine records with name, category, price, quantity, reorder level, and optional descriptive/traceability fields. | Must |
| FR-06 | The system shall support medicine search and editing. | Must |
| FR-07 | The system shall deactivate and reactivate medicine records without physically deleting them. | Must |
| FR-08 | The system shall identify low-stock medicines where quantity is less than or equal to reorder level. | Must |
| FR-09 | The system shall classify expired and near-expiry medicines using their expiry dates. | Must |
| FR-10 | The system shall allow a user to submit a sale with one or more medicine items and quantities. | Must |
| FR-11 | The system shall reject non-positive sale quantities, invalid items, and sales exceeding available stock. | Must |
| FR-12 | The system shall calculate sale amounts using stored medicine prices and record sale line items. | Must |
| FR-13 | The system shall deduct stock consistently with sale creation. | Must |
| FR-14 | The system shall display a receipt for a completed sale and support a plain-text receipt response. | Must |
| FR-15 | The system shall allow supplier records to be created and listed. | Must |
| FR-16 | The system shall record purchases associated with a supplier and medicine. | Must |
| FR-17 | The system shall distinguish arrived and pending purchases. | Must |
| FR-18 | The system shall update stock when a purchase arrives and prevent duplicate stock updates. | Must |
| FR-19 | The system shall display purchase history. | Must |
| FR-20 | The dashboard shall show medicine totals, low-stock items, expiry counts, and daily sales. | Should |

## 4. Data requirements

The current SQL schema defines the following entities:

- **users:** username, password hash, role, creation timestamp.
- **medicines:** name, barcode, generic name, category, manufacturer, price, quantity, reorder level, expiry date, batch number, description, active flag, timestamps.
- **sales:** sale date, optional user reference, total.
- **sale_items:** sale reference, medicine reference, quantity, unit price, line total.
- **suppliers:** name, phone, email, address, active flag, creation timestamp.
- **purchases:** supplier reference, medicine reference, quantity, unit price, total cost, arrival flag, stock-updated flag, purchase and arrival timestamps.

Database constraints include non-negative prices and quantities, positive sale/purchase item quantities, unique usernames, unique medicine barcodes when supplied, and foreign-key relationships.

## 5. Business rules

1. A medicine's quantity and reorder level cannot be negative.
2. A medicine is low stock when its quantity is less than or equal to its reorder level.
3. Expired means expiry date is earlier than the current date.
4. The inventory helper's default near-expiry period is 30 days; dates from today through the limit are included.
5. Inactive medicines are excluded from active inventory calculations.
6. A sale must use stored medicine prices, not a client-submitted total.
7. Sale creation and stock deduction must be transactionally consistent.
8. Pending purchases do not increase available stock.
9. An arrived purchase updates stock once; the purchase schema includes a `stock_updated` guard field.
10. Medicine records are deactivated rather than deleted to preserve historical references.

## 6. Non-functional requirements

### 6.1 Security
- Passwords are hashed.
- Protected routes require a signed-in session.
- Production must configure a strong secret key through environment variables.
- Real credentials and secrets must not be committed to source control.

### 6.2 Integrity and reliability
- Foreign-key checks are enabled on SQLite connections.
- Sales and stock updates must remain consistent.
- Purchase arrival must not apply the same stock increase twice.
- Database tests should use isolated test databases.

### 6.3 Usability
- The main modules should have consistent navigation.
- Forms should provide validation feedback.
- Inventory warnings should be easy to identify.

### 6.4 Maintainability
- Keep routes, service logic, templates, persistence, and tests separated by responsibility.
- Run the automated test suite for pull requests.

## 7. External interfaces

- Browser interface through Flask-rendered HTML.
- SQLite local persistence.
- CLI administrator setup command.
- GitHub Actions test workflow.

## 8. Acceptance criteria

A release candidate should demonstrate:
- Authentication and protected-route behavior.
- Medicine create/search/edit/deactivate/reactivate.
- Correct stock and expiry classification.
- Sale validation, price calculation, stock deduction, and receipt generation.
- Supplier and purchase workflows, including pending-to-arrived behavior.
- Passing automated tests and a completed manual smoke test.

## 9. Items requiring stakeholder confirmation

- Exact roles and permissions beyond the current authenticated-user flow.
- Whether customers, returns/refunds, tax configuration, barcode scanning, multi-branch support, and online payment are required.
- Production hosting and database choice.
- Backup, recovery, and deployment requirements.
- Receipt printer model and whether direct printing is a formal requirement.
