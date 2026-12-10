"""Web routes and pages for Sales & Billing."""
from flask import Blueprint, Response, flash, jsonify, redirect, render_template, request, session, url_for
from app.auth import login_required
from app.db import get_connection
from app.medicines import InsufficientStockError, MedicineNotFoundError
from app.sales import InvalidSaleError, SaleNotFoundError, create_sale, format_receipt, get_receipt

sales_bp = Blueprint("sales", __name__, url_prefix="/sales")


@sales_bp.get("")
@login_required
def sales_page():
    conn = get_connection()
    try:
        medicines = conn.execute(
            "SELECT id, name, generic_name, category, price, quantity FROM medicines WHERE is_active = 1 ORDER BY name COLLATE NOCASE"
        ).fetchall()
        sales = conn.execute("SELECT id, sale_date, total FROM sales ORDER BY id DESC LIMIT 50").fetchall()
    finally:
        conn.close()
    return render_template("sales.html", medicines=medicines, sales=sales)


@sales_bp.post("/checkout")
@login_required
def checkout():
    ids = request.form.getlist("medicine_id")
    quantities = request.form.getlist("quantity")
    try:
        if len(ids) != len(quantities):
            raise InvalidSaleError("Please check the sale items.")
        items = [{"medicine_id": int(mid), "quantity": int(qty)} for mid, qty in zip(ids, quantities)]
        sale_id = create_sale(items, user_id=session.get("user_id"))
    except (ValueError, TypeError, InvalidSaleError, MedicineNotFoundError, InsufficientStockError) as exc:
        flash(str(exc), "danger")
        return redirect(url_for("sales.sales_page"))
    flash(f"Sale #{sale_id} completed successfully.", "success")
    return redirect(url_for("sales.receipt", sale_id=sale_id))


@sales_bp.get("/<int:sale_id>/receipt")
@login_required
def receipt(sale_id):
    try:
        data = get_receipt(sale_id)
    except SaleNotFoundError as exc:
        return jsonify(error=str(exc)), 404
    if request.args.get("format") == "text":
        return Response(format_receipt(data), mimetype="text/plain")
    return render_template("receipt.html", receipt=data)
