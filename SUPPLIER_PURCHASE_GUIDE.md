# Supplier and Purchase Management Module

This module manages suppliers and medicine purchase orders connected to the shared SQLite database (`app/db.py` and `app/sql/02_suppliers_and_purchases.sql`).

## Database Tables
- `suppliers`: Stores supplier details (`id`, `name`, `phone`, `email`, `address`, `is_active`, `created_at`).
- `purchases`: Stores purchase records linked to `suppliers(id)` and `medicines(id)`, including `quantity`, `unit_price`, `total_cost`, `arrived`, `stock_updated`, `purchased_at`, and `arrived_at`.

## Key Features
1. **Manage Suppliers**: Add suppliers and list active/all suppliers in the shared database.
2. **Record Purchases by Medicine ID**: Link each purchase directly to `medicine_id` in the `medicines` table and validate active supplier and existing medicine records.
3. **Automatic Stock Updates on Arrival**: Increment `medicines.quantity` and update `medicines.updated_at` in the shared database when a purchase arrives immediately (`arrived=True`) or later via `mark_purchase_arrived(purchase_id)`.
4. **Purchase History & Stock Lookup**: Query purchase history (optionally filtered by `supplier_id` or `medicine_id`) and check current medicine stock.

## Running Unit Tests
```bash
python -m unittest test_supplier_purchase_management.py
