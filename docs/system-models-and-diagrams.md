# Pharmacy Management System — System Models and Diagrams

> **Source of truth:** diagrams in this document are derived from the current `main` branch, especially `app/__init__.py`, the Flask route/service modules, and the SQL scripts in `app/sql/`. Update these models whenever the implementation or schema changes.
>
> **Scope:** locally runnable Flask application backed by SQLite. A live production deployment is not part of the current delivery scope.

## 1. System context

The system boundary contains the Flask application, its modules, and the SQLite database. The external human role shown here is an authenticated pharmacy staff member. The current implementation stores a `role` value for each user, but the route decorator checks whether a user is logged in; it does not implement role-specific authorization.

```mermaid
flowchart LR
    Staff[Pharmacy staff / administrator]
    subgraph PMS[Pharmacy Management System]
      Web[Flask web application]
      Auth[Authentication]
      Catalog[Medicine management]
      Inventory[Inventory and alerts]
      Sales[Sales and billing]
      Procurement[Supplier and purchase management]
      DB[(SQLite database)]
      Web --> Auth
      Web --> Catalog
      Web --> Inventory
      Web --> Sales
      Web --> Procurement
      Auth <--> DB
      Catalog <--> DB
      Inventory <--> DB
      Sales <--> DB
      Procurement <--> DB
    end
    Staff <-->|Browser: requests and pages| Web
```

## 2. Use case model

The use cases below represent capabilities exposed by the current routes. All listed module pages/actions are protected by the login-required decorator.

```mermaid
flowchart LR
    User[Authenticated pharmacy staff]
    subgraph System[Pharmacy Management System]
      UC1((Log in))
      UC2((View dashboard))
      UC3((Browse and search medicines))
      UC4((Add or edit medicine))
      UC5((Deactivate or reactivate medicine))
      UC6((View inventory and alerts))
      UC7((Complete sale / checkout))
      UC8((View or retrieve receipt))
      UC9((Add supplier))
      UC10((Record purchase))
      UC11((Mark purchase as arrived))
      UC12((View supplier and purchase history))
      UC13((Log out))
    end
    User --- UC1
    User --- UC2
    User --- UC3
    User --- UC4
    User --- UC5
    User --- UC6
    User --- UC7
    User --- UC8
    User --- UC9
    User --- UC10
    User --- UC11
    User --- UC12
    User --- UC13
```

**Important implementation note:** administrator account creation is performed through the Flask CLI command `create-admin`, rather than a public registration use case. The current code does not demonstrate separate role-specific use cases.

## 3. Class / domain model

This model distinguishes persistent domain records from application services. The database schema is shown precisely in the ERD in Section 4.

```mermaid
classDiagram
    class User {
      +int id
      +string username
      +string password_hash
      +string role
      +datetime created_at
    }
    class Medicine {
      +int id
      +string name
      +string barcode
      +string generic_name
      +string category
      +string manufacturer
      +float price
      +int quantity
      +int reorder_level
      +date expiry_date
      +string batch_number
      +string description
      +bool is_active
    }
    class Sale {
      +int id
      +datetime sale_date
      +int user_id
      +float total
    }
    class SaleItem {
      +int id
      +int sale_id
      +int medicine_id
      +int quantity
      +float unit_price
      +float line_total
    }
    class SaleDetails {
      +int sale_id
      +string customer_name
      +string customer_phone
      +string payment_method
      +float subtotal
      +float discount_amount
      +float tax_amount
      +float tax_rate
    }
    class Supplier {
      +int id
      +string name
      +string phone
      +string email
      +string address
      +bool is_active
    }
    class Purchase {
      +int id
      +int supplier_id
      +int medicine_id
      +int quantity
      +float unit_price
      +float total_cost
      +bool arrived
      +bool stock_updated
      +datetime purchased_at
      +datetime arrived_at
    }
    class SupplierPurchaseManager {
      +add_supplier()
      +list_suppliers()
      +record_purchase()
      +mark_purchase_arrived()
      +get_purchase_history()
    }
    class SalesService {
      +create_sale()
      +get_receipt()
      +format_receipt()
    }
    User "0..1" --> "0..*" Sale : records
    Sale "1" *-- "1..*" SaleItem : contains
    Sale "1" *-- "0..1" SaleDetails : has details
    Medicine "1" <-- "0..*" SaleItem : sold as
    Supplier "1" <-- "0..*" Purchase : supplies
    Medicine "1" <-- "0..*" Purchase : replenished by
    SupplierPurchaseManager ..> Supplier
    SupplierPurchaseManager ..> Purchase
    SupplierPurchaseManager ..> Medicine : adjusts stock
    SalesService ..> Sale
    SalesService ..> SaleItem
    SalesService ..> SaleDetails
    SalesService ..> Medicine : adjusts stock
```

## 4. Database ERD — actual SQLite schema

The following entities, attributes, primary keys, foreign keys, and cardinalities come from the SQL scripts in `app/sql/`.

```mermaid
erDiagram
    USERS {
      INTEGER id PK
      TEXT username UK
      TEXT password_hash
      TEXT role
      TEXT created_at
    }
    MEDICINES {
      INTEGER id PK
      TEXT name
      TEXT barcode UK
      TEXT generic_name
      TEXT category
      TEXT manufacturer
      REAL price
      INTEGER quantity
      INTEGER reorder_level
      TEXT expiry_date
      TEXT batch_number
      TEXT description
      INTEGER is_active
      TEXT created_at
      TEXT updated_at
    }
    SALES {
      INTEGER id PK
      TEXT sale_date
      INTEGER user_id FK
      REAL total
    }
    SALE_ITEMS {
      INTEGER id PK
      INTEGER sale_id FK
      INTEGER medicine_id FK
      INTEGER quantity
      REAL unit_price
      REAL line_total
    }
    SALE_DETAILS {
      INTEGER sale_id PK, FK
      TEXT customer_name
      TEXT customer_phone
      TEXT payment_method
      REAL subtotal
      REAL discount_amount
      REAL tax_amount
      REAL tax_rate
    }
    SUPPLIERS {
      INTEGER id PK
      TEXT name
      TEXT phone
      TEXT email
      TEXT address
      INTEGER is_active
      TEXT created_at
    }
    PURCHASES {
      INTEGER id PK
      INTEGER supplier_id FK
      INTEGER medicine_id FK
      INTEGER quantity
      REAL unit_price
      REAL total_cost
      INTEGER arrived
      INTEGER stock_updated
      TEXT purchased_at
      TEXT arrived_at
    }
    USERS o|--o{ SALES : records
    SALES ||--|{ SALE_ITEMS : contains
    SALES ||--o| SALE_DETAILS : has
    MEDICINES ||--o{ SALE_ITEMS : appears_in
    SUPPLIERS ||--o{ PURCHASES : provides
    MEDICINES ||--o{ PURCHASES : ordered_as
```

**ERD notes**
- `sales.user_id` is nullable, so a sale may have no linked user record.
- `sale_details.sale_id` is both its primary key and a foreign key to `sales.id`, giving at most one details row per sale. The application creates one during checkout.
- `sale_items` stores the medicine, quantity, unit price, and line total for each sale line.
- `purchases` references one supplier and one medicine per purchase record.
- The schema does not define a separate many-to-many purchase-line table; each purchase row refers to one medicine.
- The `arrived` and `stock_updated` flags are persisted on `purchases` to control receipt/stock updates.

## 5. Sequence diagram — login

```mermaid
sequenceDiagram
    actor Staff
    participant Browser
    participant Flask as Flask auth route
    participant DB as SQLite
    Staff->>Browser: Enter username and password
    Browser->>Flask: POST /login
    Flask->>DB: SELECT user by username
    DB-->>Flask: User row or no result
    alt User exists and password hash matches
      Flask->>Flask: Clear session and set user_id, username, role
      Flask-->>Browser: Redirect to dashboard
      Browser-->>Staff: Display dashboard
    else Invalid credentials
      Flask-->>Browser: Flash invalid-credentials message
      Browser-->>Staff: Redisplay login page
    end
```

## 6. Sequence diagram — medicine creation

```mermaid
sequenceDiagram
    actor Staff
    participant Browser
    participant Route as Medicine route
    participant Service as Medicine service
    participant DB as SQLite
    Staff->>Browser: Open Add Medicine and enter fields
    Browser->>Route: GET /medicines/new
    Route-->>Browser: Render medicine form
    Staff->>Browser: Submit medicine form
    Browser->>Route: POST /medicines/new
    Route->>Service: add_medicine(form)
    Service->>Service: Validate and normalize fields
    alt Validation succeeds
      Service->>DB: INSERT medicine
      DB-->>Service: New medicine ID
      Service-->>Route: Success
      Route-->>Browser: Flash success and redirect to medicine list
    else Validation fails
      Service-->>Route: ValidationError
      Route-->>Browser: Re-render form with field errors (HTTP 400)
    end
```

## 7. Sequence diagram — sales checkout and receipt

```mermaid
sequenceDiagram
    actor Staff
    participant Browser
    participant Route as Sales route
    participant Service as Sales service
    participant DB as SQLite
    Staff->>Browser: Build cart and submit checkout
    Browser->>Route: POST /sales/checkout
    Route->>Service: create_sale(items, customer, payment, discount, tax)
    Service->>Service: Validate item IDs and quantities
    Service->>DB: BEGIN IMMEDIATE
    loop Each distinct medicine in cart
      Service->>DB: Read active medicine price
      DB-->>Service: Current database price
    end
    Service->>Service: Calculate subtotal, discount, tax and total
    Service->>DB: INSERT sales
    Service->>DB: INSERT sale_details
    loop Each sale line
      Service->>DB: INSERT sale_items
      Service->>DB: Decrease medicine quantity
    end
    alt All operations succeed
      Service->>DB: COMMIT
      Service-->>Route: sale_id
      Route-->>Browser: Redirect to /sales/{id}/receipt
      Browser->>Route: GET receipt
      Route->>DB: Read sale, details and sale items
      DB-->>Route: Receipt data
      Route-->>Browser: Render receipt
    else Any validation or database error
      Service->>DB: ROLLBACK
      Service-->>Route: Error
      Route-->>Browser: Flash error and redirect to sales page
    end
```

## 8. Sequence diagram — purchase arrival and stock update

```mermaid
sequenceDiagram
    actor Staff
    participant Browser
    participant Route as Supplier route
    participant Manager as SupplierPurchaseManager
    participant DB as SQLite
    Staff->>Browser: Mark a pending purchase as arrived
    Browser->>Route: POST /suppliers/purchases/{id}/arrived
    Route->>Manager: mark_purchase_arrived(purchase_id)
    Manager->>DB: SELECT purchase
    DB-->>Manager: Purchase row
    alt Purchase exists and stock_updated = 0
      Manager->>DB: Increase medicine quantity
      Manager->>DB: Set arrived=1, stock_updated=1, arrived_at
      Manager->>DB: COMMIT
      Manager-->>Route: Updated purchase
      Route-->>Browser: Success message and redirect
    else Purchase already updated
      Manager-->>Route: Existing purchase (no second stock increase)
      Route-->>Browser: Success message and redirect
    else Purchase not found
      Manager-->>Route: ValueError
      Route-->>Browser: Error message and redirect
    end
```

## 9. Activity diagram — sales checkout

```mermaid
flowchart TD
    A([Start]) --> B[Select medicines and quantities]
    B --> C[Submit checkout]
    C --> D{Cart valid and non-empty?}
    D -- No --> E[Show validation error]
    E --> B
    D -- Yes --> F[Begin database transaction]
    F --> G[Read current prices for active medicines]
    G --> H{All medicines available and stock sufficient?}
    H -- No --> I[Rollback transaction and show error]
    I --> B
    H -- Yes --> J[Calculate subtotal, discount, tax and total]
    J --> K[Create sale and sale details]
    K --> L[Create sale item rows and deduct stock]
    L --> M{All writes succeed?}
    M -- No --> I
    M -- Yes --> N[Commit transaction]
    N --> O[Display receipt]
    O --> P([End])
```

## 10. Activity diagram — purchase processing

```mermaid
flowchart TD
    A([Start]) --> B[Select supplier, medicine, quantity and unit price]
    B --> C{Input valid and supplier active?}
    C -- No --> D[Show validation error]
    D --> B
    C -- Yes --> E{Delivery already arrived?}
    E -- Yes --> F[Record purchase as arrived]
    F --> G[Increase medicine stock]
    G --> H[Set stock_updated = 1 and arrived_at]
    E -- No --> I[Record purchase as pending]
    I --> J[Keep medicine stock unchanged]
    H --> K[Save purchase]
    J --> K
    K --> L[Show updated purchase history]
    L --> M{Pending purchase later received?}
    M -- Yes --> N[Check stock_updated flag]
    N --> O{Already updated?}
    O -- No --> P[Increase stock once and set arrived flags]
    O -- Yes --> Q[Do not increase stock again]
    P --> R([End])
    Q --> R
    M -- No --> R
```

## 11. State machine — purchase lifecycle

```mermaid
stateDiagram-v2
    [*] --> Pending: Purchase recorded with arrived = 0
    [*] --> Arrived: Purchase recorded with arrived = 1
    Pending --> Arrived: Mark as arrived / stock updated once
    Arrived --> Arrived: Repeated arrival request / no second stock update
```

The state machine is derived from the `arrived` and `stock_updated` fields and the `mark_purchase_arrived` implementation. It intentionally does not invent cancellation, return, or approval states.

## 12. Component / architecture view

```mermaid
flowchart TB
    Client[Web browser]
    subgraph Flask[Flask application]
      Factory[Application factory: create_app]
      Auth[auth.py: login, logout, dashboard]
      MedicineViews[medicine_views.py: medicine pages]
      MedicineService[medicines.py: catalog and stock service]
      Inventory[inventory.py: stock and expiry views]
      SalesRoutes[sales_routes.py: sales pages and checkout]
      SalesService[sales.py: sale transaction and receipt]
      SupplierRoutes[supplier_routes.py: supplier/purchase pages]
      SupplierService[supplier_purchase_management.py]
      DBLayer[app/db.py: connection and schema initialization]
    end
    SQL[(SQLite pharmacy.db)]
    Client <--> Factory
    Factory --> Auth
    Factory --> MedicineViews
    Factory --> Inventory
    Factory --> SalesRoutes
    Factory --> SupplierRoutes
    MedicineViews --> MedicineService
    SalesRoutes --> SalesService
    SupplierRoutes --> SupplierService
    SupplierService --> MedicineService
    Auth --> DBLayer
    MedicineService --> DBLayer
    Inventory --> DBLayer
    SalesService --> DBLayer
    SupplierService --> DBLayer
    DBLayer <--> SQL
```

## 13. Implementation facts and documentation limits

- The application uses Flask's application factory and registers separate blueprints for authentication, medicine pages, inventory, sales, and suppliers.
- SQLite schema initialization runs the SQL scripts in sorted filename order.
- CSRF protection is enabled in the application configuration.
- Passwords are stored as Werkzeug-generated password hashes.
- Sales calculate prices from the database and save sale, sale details, sale items, and stock deductions in one transaction.
- Pending purchases do not increase stock. Marking a purchase as arrived updates stock only when `stock_updated = 0`.
- Medicine records support deactivation/reactivation; the application avoids physically deleting medicine records to preserve references.
- The current route guard checks for a logged-in session. Although users have a `role` field, role-based access control is not demonstrated by the inspected route code.
- The repository README documents local setup and test execution. It does not establish that the application is deployed to a live production host.
