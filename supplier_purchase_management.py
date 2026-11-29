from datetime import datetime


class SupplierPurchaseManager:
    def __init__(self):
        # suppliers: {supplier_id: {"name": str, "phone": str}}
        self.suppliers = {}
        # medicines_stock: {medicine_name: quantity}
        self.medicines_stock = {}
        # purchases: list of purchase records
        self.purchases = []
        self._next_supplier_id = 1
        self._next_purchase_id = 1

    # 1. Managing Suppliers
    def add_supplier(self, name: str, phone: str) -> dict:
        supplier_id = self._next_supplier_id
        self._next_supplier_id += 1
        supplier = {
            "id": supplier_id,
            "name": name.strip(),
            "phone": phone.strip(),
        }
        self.suppliers[supplier_id] = supplier
        return supplier

    def list_suppliers(self) -> list:
        return list(self.suppliers.values())

    # 2 & 3. Recording Medicine Purchases & Updating Stock on Arrival
    def record_purchase(
        self,
        supplier_id: int,
        medicine_name: str,
        quantity: int,
        unit_price: float,
        arrived: bool = True,
    ) -> dict:
        if supplier_id not in self.suppliers:
            raise ValueError(f"Supplier ID {supplier_id} not found.")
        if quantity <= 0:
            raise ValueError("Quantity must be greater than zero.")
        if unit_price < 0:
            raise ValueError("Unit price cannot be negative.")

        med_key = medicine_name.strip().lower()
        total_cost = round(quantity * unit_price, 2)

        purchase_record = {
            "purchase_id": self._next_purchase_id,
            "supplier_id": supplier_id,
            "supplier_name": self.suppliers[supplier_id]["name"],
            "medicine_name": medicine_name.strip(),
            "quantity": quantity,
            "unit_price": unit_price,
            "total_cost": total_cost,
            "arrived": arrived,
            "stock_updated": arrived,
            "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        self._next_purchase_id += 1

        if arrived:
            self.medicines_stock[med_key] = self.medicines_stock.get(med_key, 0) + quantity

        self.purchases.append(purchase_record)
        return purchase_record

    def mark_purchase_arrived(self, purchase_id: int) -> dict:
        for record in self.purchases:
            if record["purchase_id"] == purchase_id:
                if record["stock_updated"]:
                    return record
                med_key = record["medicine_name"].lower()
                self.medicines_stock[med_key] = (
                    self.medicines_stock.get(med_key, 0) + record["quantity"]
                )
                record["arrived"] = True
                record["stock_updated"] = True
                return record
        raise ValueError(f"Purchase ID {purchase_id} not found.")

    # 4. Tracking Purchase History
    def get_purchase_history(self, supplier_id: int = None) -> list:
        if supplier_id is None:
            return list(self.purchases)
        return [p for p in self.purchases if p["supplier_id"] == supplier_id]

    def get_stock(self) -> dict:
        return dict(self.medicines_stock)


if __name__ == "__main__":
    manager = SupplierPurchaseManager()

    # Example usage
    s1 = manager.add_supplier("Delta Pharma", "01012345678")
    p1 = manager.record_purchase(
        supplier_id=s1["id"],
        medicine_name="Panadol Extra",
        quantity=50,
        unit_price=25.0,
        arrived=True,
    )

    print("Supplier added:", s1)
    print("Purchase recorded:", p1)
    print("Current stock:", manager.get_stock())
    print("Purchase history:", manager.get_purchase_history())
