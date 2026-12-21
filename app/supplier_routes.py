"""Web interface for supplier and purchase management."""
from datetime import date
from flask import Blueprint, flash, redirect, render_template, request, url_for
from supplier_purchase_management import SupplierPurchaseManager
from app.db import get_connection
from app.auth import login_required

supplier_bp = Blueprint("suppliers", __name__, url_prefix="/suppliers")
manager = SupplierPurchaseManager()


@supplier_bp.get("")
@login_required
def index():
    suppliers = manager.list_suppliers(active_only=False)
    purchases = manager.get_purchase_history()
    conn = get_connection()
    try:
        medicines = conn.execute(
            "SELECT id, name, quantity, price FROM medicines WHERE is_active = 1 ORDER BY name COLLATE NOCASE"
        ).fetchall()
    finally:
        conn.close()
    month_prefix = date.today().strftime("%Y-%m")
    spend_month = sum(
        float(p["total_cost"]) for p in purchases
        if str(p.get("purchased_at", ""))[:7] == month_prefix
    )
    return render_template(
        "suppliers.html",
        suppliers=suppliers,
        purchases=purchases,
        medicines=medicines,
        currency="EGP",
        add_supplier_url=url_for("suppliers.add"),
        purchase_url=url_for("suppliers.purchase"),
        kpis={
            "active_suppliers": sum(1 for s in suppliers if s.get("is_active")),
            "pending": sum(1 for p in purchases if not p.get("arrived")),
            "received": sum(1 for p in purchases if p.get("arrived")),
            "spend_month": spend_month,
        },
    )


@supplier_bp.post("/add")
@login_required
def add():
    try:
        manager.add_supplier(
            request.form.get("name", ""),
            request.form.get("phone"),
            request.form.get("email"),
            request.form.get("address"),
        )
        flash("Supplier added successfully.", "success")
    except (ValueError, AttributeError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("suppliers.index"))


@supplier_bp.post("/purchase")
@login_required
def purchase():
    try:
        manager.record_purchase(
            supplier_id=int(request.form.get("supplier_id", "")),
            medicine_id=int(request.form.get("medicine_id", "")),
            quantity=int(request.form.get("quantity", "")),
            unit_price=float(request.form.get("unit_price", "")),
            arrived=request.form.get("arrived") == "1",
        )
        flash("Purchase recorded. Stock was updated only if the delivery has arrived.", "success")
    except (ValueError, TypeError) as exc:
        flash(str(exc), "danger")
    return redirect(url_for("suppliers.index"))


@supplier_bp.post("/purchases/<int:purchase_id>/arrived")
@login_required
def mark_arrived(purchase_id):
    try:
        manager.mark_purchase_arrived(purchase_id)
        flash("Purchase marked as arrived and stock updated.", "success")
    except ValueError as exc:
        flash(str(exc), "danger")
    return redirect(url_for("suppliers.index"))
