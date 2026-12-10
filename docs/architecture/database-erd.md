# Database Entity-Relationship Diagram

**Source of truth:** SQL files in `app/sql/` on `main` (01_medicines.sql through 04_suppliers_and_purchases.sql).

```mermaid
erDiagram
    USERS ||--o{ SALES : records
    SALES ||--|{ SALE_ITEMS : contains
    MEDICINES ||--o{ SALE_ITEMS : sold_as
    SUPPLIERS ||--o{ PURCHASES : provides
    MEDICINES ||--o{ PURCHASES : replenished_by

    USERS {
        int id PK
        text username UK
        text password_hash
        text role
        text created_at
    }
    MEDICINES {
        int id PK
        text name
        text barcode UK
        text generic_name
        text category
        text manufacturer
        real price
        int quantity
        int reorder_level
        text expiry_date
        text batch_number
        text description
        int is_active
        text created_at
        text updated_at
    }
    SALES {
        int id PK
        text sale_date
        int user_id FK
        real total
    }
    SALE_ITEMS {
        int id PK
        int sale_id FK
        int medicine_id FK
        int quantity
        real unit_price
        real line_total
    }
    SUPPLIERS {
        int id PK
        text name
        text phone
        text email
        text address
        int is_active
        text created_at
    }
    PURCHASES {
        int id PK
        int supplier_id FK
        int medicine_id FK
        int quantity
        real unit_price
        real total_cost
        int arrived
        int stock_updated
        text purchased_at
        text arrived_at
    }
```

## Relationship notes

- A user may be associated with multiple sales; `sales.user_id` is nullable.
- A sale has one or more sale-item records in normal checkout usage. The schema enforces each sale item to reference one sale and one medicine.
- A medicine can appear in many sale-item records.
- A supplier can have many purchases.
- A medicine can be referenced by many purchases.
- `sale_items.sale_id` cascades on sale deletion; medicine and user/supplier/purchase references use the declared foreign keys.
- SQL constraints enforce non-negative medicine price and quantity, non-negative reorder level, positive sale/purchase quantities, non-negative totals/prices, and boolean-like 0/1 flags.

## Verification boundary

This diagram reflects the four current SQL schema files. It describes the database schema, not every business rule or UI workflow. Do not add customer, invoice, payment, branch, or stock-movement entities unless the schema is deliberately extended.
