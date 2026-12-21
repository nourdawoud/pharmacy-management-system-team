"""Web routes and pages for Sales & Billing."""
from flask import Blueprint, Response, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from app.auth import login_required
from app.db import get_connection
from app.medicines import InsufficientStockError, MedicineNotFoundError
from app.sales import InvalidSaleError, SaleNotFoundError, create_sale, format_receipt, get_receipt
from app.time_utils import pharmacy_today, local_day_utc_bounds

sales_bp = Blueprint("sales", __name__, url_prefix="/sales")


@sales_bp.get("")
@login_required
def sales_page():
    conn = get_connection()
    try:
        products = conn.execute(
            """SELECT id, name, generic_name, category, barcode, price, quantity,
                      reorder_level FROM medicines WHERE is_active = 1
               ORDER BY name COLLATE NOCASE"""
        ).fetchall()
        rows = conn.execute(
            """SELECT s.id, s.sale_date, s.total,
                      sd.customer_name, sd.customer_phone, sd.payment_method,
                      sd.subtotal, sd.discount_amount, sd.tax_amount,
                      COUNT(si.id) AS items_count
               FROM sales s LEFT JOIN sale_details sd ON sd.sale_id = s.id
               LEFT JOIN sale_items si ON si.sale_id = s.id
               GROUP BY s.id ORDER BY datetime(s.sale_date) DESC, s.id DESC LIMIT 50"""
        ).fetchall()
        today_start, today_end = local_day_utc_bounds(pharmacy_today())
        today = conn.execute(
            """SELECT COUNT(*) AS transactions, COALESCE(SUM(total), 0) AS revenue
               FROM sales WHERE sale_date >= ? AND sale_date < ?""",
            (today_start, today_end),
        ).fetchone()
        recent_sales = []
        for row in rows:
            sale = dict(row)
            line_rows = conn.execute(
                """SELECT m.name, si.quantity AS qty, si.unit_price AS price
                   FROM sale_items si JOIN medicines m ON m.id = si.medicine_id
                   WHERE si.sale_id = ? ORDER BY si.id""",
                (sale["id"],),
            ).fetchall()
            recent_sales.append({
                "id": sale["id"],
                "invoice": f"INV-{sale['id']:05d}",
                "date": sale["sale_date"],
                "customer": sale["customer_name"] or "Walk-in",
                "phone": sale["customer_phone"] or "",
                "payment_method": sale["payment_method"] or "cash",
                "subtotal": sale["subtotal"] if sale["subtotal"] is not None else sale["total"],
                "discount": sale["discount_amount"] or 0,
                "tax": sale["tax_amount"] or 0,
                "total": sale["total"],
                "status": "Completed",
                "items_count": sale["items_count"],
                "lines": [dict(x) for x in line_rows],
            })
    finally:
        conn.close()
    revenue = float(today["revenue"] or 0)
    count = int(today["transactions"] or 0)
    return render_template(
        "sales.html",
        products=products,
        medicines=products,
        recent_sales=recent_sales,
        sales=recent_sales,
        categories=sorted({p["category"] for p in products if p["category"]}),
        currency=current_app.config.get("CURRENCY", "EGP"),
        tax_rate=float(current_app.config.get("SALES_TAX_RATE", 14.0)),
        checkout_url=url_for("sales.checkout"),
        kpis={"revenue": revenue, "transactions": count,
              "avg_basket": revenue / count if count else 0, "pending": 0},
    )


@sales_bp.post("/checkout")
@login_required
def checkout():
    ids = request.form.getlist("medicine_id")
    quantities = request.form.getlist("quantity")
    try:
        if len(ids) != len(quantities):
            raise InvalidSaleError("Please check the sale items.")
        items = [{"medicine_id": int(mid), "quantity": int(qty)}
                 for mid, qty in zip(ids, quantities)]
        sale_id = create_sale(
            items,
            user_id=session.get("user_id"),
            customer_name=request.form.get("customer_name", ""),
            customer_phone=request.form.get("customer_phone", ""),
            payment_method=request.form.get("payment_method", "cash"),
            discount_value=request.form.get("discount_value", "0"),
            discount_type=request.form.get("discount_type", "amount"),
            apply_tax=request.form.get("apply_tax") == "1",
            tax_rate=float(current_app.config.get("SALES_TAX_RATE", 14.0)),
        )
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
