# Supplier and Purchase Management Module

This module handles supplier records, medicine purchase transactions, arrival stock updates, and purchase history tracking in Python.

## File
- `supplier_purchase_management.py`

## Available Methods in `SupplierPurchaseManager`

| Method | Parameters | Description |
| :--- | :--- | :--- |
| `add_supplier(name, phone)` | `name: str`, `phone: str` | Adds a new supplier and returns its record with a unique `id`. |
| `list_suppliers()` | None | Returns a list of all registered suppliers. |
| `record_purchase(supplier_id, medicine_name, quantity, unit_price, arrived=True)` | `supplier_id: int`, `medicine_name: str`, `quantity: int`, `unit_price: float`, `arrived: bool` | Records a medicine purchase and updates stock if `arrived=True`. |
| `mark_purchase_arrived(purchase_id)` | `purchase_id: int` | Marks a pending purchase as arrived and adds its quantity to stock once. |
| `get_purchase_history(supplier_id=None)` | `supplier_id: int \| None` | Returns all purchases or filters purchase history by supplier ID. |
| `get_stock()` | None | Returns a dictionary of current medicine quantities in stock. |

## Quick Example

```python
from supplier_purchase_management import SupplierPurchaseManager

manager = SupplierPurchaseManager()
supplier = manager.add_supplier("Delta Pharma", "01012345678")
manager.record_purchase(supplier["id"], "Panadol Extra", 50, 25.0, arrived=True)

print(manager.get_stock())
print(manager.get_purchase_history())
