# Use Case Diagram

**Scope:** Current functionality evidenced by the Flask routes, services, and SQL schema. The diagram intentionally uses one authenticated staff actor because the repository does not yet establish a complete role/permission matrix.

```mermaid
flowchart LR
    Staff([Authenticated pharmacy staff])
    Admin([Administrator])

    subgraph PMS[Pharmacy Management System]
      UC1((Log in / log out))
      UC2((View dashboard))
      UC3((Manage medicines))
      UC4((Search medicine catalog))
      UC5((Review inventory alerts))
      UC6((Record sale))
      UC7((View / print receipt))
      UC8((Manage suppliers))
      UC9((Record purchase))
      UC10((Mark purchase arrived))
      UC11((Create administrator account))
    end

    Staff --> UC1
    Staff --> UC2
    Staff --> UC3
    Staff --> UC4
    Staff --> UC5
    Staff --> UC6
    Staff --> UC7
    Staff --> UC8
    Staff --> UC9
    Staff --> UC10
    Admin --> UC11
```

## Use case notes

| Use case | Main outcome | Important rule |
|---|---|---|
| Log in / log out | Starts or clears the authenticated session. | Passwords are checked against stored hashes; protected pages require a session. |
| View dashboard | Shows medicine totals, low-stock items, expiry counts, and daily sales. | Dashboard values are calculated from current database records. |
| Manage medicines | Creates, edits, deactivates, or reactivates medicine records. | Deactivation preserves transaction references. |
| Search medicine catalog | Finds medicine records by supported search fields. | Active/inactive filtering follows the catalog route behavior. |
| Review inventory alerts | Identifies low-stock, expired, and near-expiry items. | Low stock is quantity less than or equal to reorder level. |
| Record sale | Saves sale and line items and reduces stock. | Server-side prices and transaction consistency are required. |
| View / print receipt | Displays the saved sale receipt. | Printing is browser-mediated; silent thermal printing is not confirmed. |
| Manage suppliers | Creates and lists supplier records. | Supplier records are stored in SQLite. |
| Record purchase | Records a supplier purchase. | Pending purchases do not increase stock. |
| Mark purchase arrived | Marks delivery as arrived and updates stock. | Stock update must happen once only. |
| Create administrator account | Creates or updates an administrator through the Flask CLI. | Credentials are supplied through environment variables or a secure prompt. |

## Verification boundary

This is a functional use-case view, not proof of fine-grained authorization. Although the user table has a `role` field, the current routes do not establish distinct permissions for multiple staff roles. Confirm the actor model with the project team before adding cashier, pharmacist, or manager-specific use cases.
