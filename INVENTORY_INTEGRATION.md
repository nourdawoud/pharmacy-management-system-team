# Inventory & Alerts Integration

## Shared medicine table contract

The inventory feature expects the `medicines` table to contain:

| Column | Type | Purpose |
|---|---|---|
| `id` | INTEGER PRIMARY KEY | Medicine identifier |
| `name` | TEXT | Medicine name |
| `quantity` | INTEGER | Current stock |
| `reorder_level` | INTEGER | Low-stock threshold |
| `expiry_date` | TEXT, nullable | Expiry date in ISO format (`YYYY-MM-DD`) |

Other medicine fields can be added by the Medicine Management feature without affecting this module.

## Register the inventory page

The application must use Flask and provide a database getter that returns a SQLite connection. Set `row_factory = sqlite3.Row` on that connection.

```python
from inventory import create_inventory_blueprint

app.register_blueprint(create_inventory_blueprint(get_db))
```

The page is available at `/inventory`. The template is in `templates/inventory.html`.

## Alert rules

- Low stock: `quantity <= reorder_level`.
- Expired: expiry date is earlier than today.
- Expiring soon: expiry date is today through 30 days from today, inclusive.
- A missing or invalid expiry date does not create an expiry alert.

## Tests

Run the inventory tests with:

```bash
pytest -q tests/test_inventory.py
```
