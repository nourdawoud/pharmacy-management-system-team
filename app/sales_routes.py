"""Web routes and pages for Sales & Billing."""
from flask import Blueprint, abort, Response, current_app, flash, jsonify, redirect, render_template, request, session, url_for
from app.time_utils import pharmacy_today, local_day_utc_bounds, utc_timestamp_bounds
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


def _parse_report_dates():
    """Validate an optional inclusive date range for sales reports."""
    from datetime import date, timedelta

    start = request.args.get("start_date", "").strip()
    end = request.args.get("end_date", "").strip()
    try:
        start_day = date.fromisoformat(start) if start else None
        end_day = date.fromisoformat(end) if end else None
    except ValueError:
        return None, None, "Dates must use YYYY-MM-DD format."
    if start_day and end_day and start_day > end_day:
        return None, None, "Start date cannot be after end date."
    # sale_date is stored as SQLite UTC timestamps; use a half-open range.
    start_bound = f"{start_day.isoformat()} 00:00:00" if start_day else None
    end_bound = (
        f"{(end_day + timedelta(days=1)).isoformat()} 00:00:00"
        if end_day else None
    )
    return start_bound, end_bound, None


def _filtered_sales(where_extra="", extra_params=()):
    """Return parameterized sale filters shared by history and CSV export."""
    clauses = []
    params = []
    start, end, error = _parse_report_dates()
    if error:
        raise ValueError(error)
    if start:
        clauses.append("s.sale_date >= ?")
        params.append(start)
    if end:
        clauses.append("s.sale_date < ?")
        params.append(end)
    payment = request.args.get("payment_method", "").strip().lower()
    if payment:
        if payment not in ("cash", "card", "wallet", "insurance"):
            raise ValueError("Invalid payment method.")
        clauses.append("sd.payment_method = ?")
        params.append(payment)
    query = request.args.get("q", "").strip()
    if query:
        clauses.append(
            "(CAST(s.id AS TEXT) LIKE ? OR COALESCE(sd.customer_name, '') LIKE ? "
            "OR COALESCE(sd.customer_phone, '') LIKE ?)"
        )
        pattern = f"%{query}%"
        params.extend([pattern, pattern, pattern])
    if where_extra:
        clauses.append(where_extra)
        params.extend(extra_params)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return where, params


@sales_bp.get("/history")
@login_required
def sales_history():
    """Search and paginate invoices by number, customer, phone, date, and payment."""
    try:
        where, params = _filtered_sales()
        page = max(1, int(request.args.get("page", "1")))
        per_page = min(100, max(1, int(request.args.get("per_page", "20"))))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = get_connection()
    try:
        total = conn.execute(
            "SELECT COUNT(*) FROM sales s LEFT JOIN sale_details sd ON sd.sale_id=s.id" + where,
            params,
        ).fetchone()[0]
        rows = conn.execute(
            """SELECT s.id, s.sale_date, s.total, sd.customer_name,
                      sd.customer_phone, sd.payment_method
               FROM sales s LEFT JOIN sale_details sd ON sd.sale_id=s.id"""
            + where + " ORDER BY datetime(s.sale_date) DESC, s.id DESC LIMIT ? OFFSET ?",
            params + [per_page, (page - 1) * per_page],
        ).fetchall()
        return jsonify(
            sales=[{
                "id": row["id"], "invoice": f"INV-{row['id']:05d}",
                "date": row["sale_date"], "total": row["total"],
                "customer": row["customer_name"] or "Walk-in",
                "phone": row["customer_phone"] or "",
                "payment_method": row["payment_method"] or "cash",
            } for row in rows],
            page=page, per_page=per_page, total=total,
            pages=(total + per_page - 1) // per_page,
        )
    finally:
        conn.close()


@sales_bp.get("/export.csv")
@login_required
def export_sales_csv():
    """Export filtered sales history for reconciliation and bookkeeping."""
    import csv
    from io import StringIO

    try:
        where, params = _filtered_sales()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT s.id, s.sale_date, sd.customer_name, sd.customer_phone,
                      sd.payment_method, sd.subtotal, sd.discount_amount,
                      sd.tax_amount, s.total
               FROM sales s LEFT JOIN sale_details sd ON sd.sale_id=s.id"""
            + where + " ORDER BY datetime(s.sale_date) DESC, s.id DESC",
            params,
        ).fetchall()
    finally:
        conn.close()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "Invoice", "Date", "Customer", "Phone", "Payment method",
        "Subtotal", "Discount", "Tax", "Total",
    ])

    def safe_cell(value):
        # Spreadsheet applications may execute cells beginning with formula markers.
        if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
            return "'" + value
        return value

    for row in rows:
        writer.writerow([
            f"INV-{row['id']:05d}", safe_cell(row["sale_date"]),
            safe_cell(row["customer_name"] or "Walk-in"),
            safe_cell(row["customer_phone"] or ""),
            safe_cell(row["payment_method"] or "cash"),
            row["subtotal"] if row["subtotal"] is not None else row["total"],
            row["discount_amount"] or 0, row["tax_amount"] or 0, row["total"],
        ])
    return Response(
        output.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sales-report.csv"},
    )


@sales_bp.get("/reports/summary")
@login_required
def sales_summary_report():
    """Return revenue, transaction count, average sale, discounts, and tax."""
    try:
        where, params = _filtered_sales()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT COUNT(*) AS transactions, COALESCE(SUM(s.total), 0) AS revenue,
                      COALESCE(AVG(s.total), 0) AS average_sale,
                      COALESCE(SUM(sd.discount_amount), 0) AS discounts,
                      COALESCE(SUM(sd.tax_amount), 0) AS tax_collected
               FROM sales s LEFT JOIN sale_details sd ON sd.sale_id=s.id"""
            + where, params,
        ).fetchone()
        return jsonify({key: row[key] for key in row.keys()})
    finally:
        conn.close()


@sales_bp.get("/reports/payment-methods")
@login_required
def sales_payment_report():
    """Break down transaction count and revenue by payment method."""
    try:
        where, params = _filtered_sales()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT COALESCE(sd.payment_method, 'cash') AS payment_method,
                      COUNT(*) AS transactions, COALESCE(SUM(s.total), 0) AS revenue
               FROM sales s LEFT JOIN sale_details sd ON sd.sale_id=s.id"""
            + where + " GROUP BY COALESCE(sd.payment_method, 'cash')"
            + " ORDER BY revenue DESC",
            params,
        ).fetchall()
        return jsonify(payment_methods=[dict(row) for row in rows])
    finally:
        conn.close()


@sales_bp.get("/reports/top-products")
@login_required
def sales_top_products_report():
    """Rank medicines by units sold and sales value for the selected period."""
    start, end, error = _parse_report_dates()
    if error:
        return jsonify(error=error), 400
    clauses = []
    params = []
    if start:
        clauses.append("s.sale_date >= ?")
        params.append(start)
    if end:
        clauses.append("s.sale_date < ?")
        params.append(end)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT m.id AS medicine_id, m.name,
                      SUM(si.quantity) AS units_sold,
                      ROUND(SUM(si.line_total), 2) AS revenue
               FROM sale_items si JOIN sales s ON s.id=si.sale_id
               JOIN medicines m ON m.id=si.medicine_id"""
            + where + " GROUP BY m.id, m.name"
            + " ORDER BY units_sold DESC, revenue DESC LIMIT 20",
            params,
        ).fetchall()
        return jsonify(products=[dict(row) for row in rows])
    finally:
        conn.close()


@sales_bp.get("/customers/<phone>/history")
@login_required
def customer_sales_history(phone):
    """Retrieve a customer's past invoices using their exact stored phone number."""
    normalized = phone.strip()
    if not normalized or len(normalized) > 40:
        return jsonify(error="Provide a valid customer phone number."), 400
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT s.id, s.sale_date, s.total, sd.payment_method
               FROM sales s JOIN sale_details sd ON sd.sale_id=s.id
               WHERE sd.customer_phone = ?
               ORDER BY datetime(s.sale_date) DESC, s.id DESC""",
            (normalized,),
        ).fetchall()
        return jsonify(
            phone=normalized,
            sales=[{
                "id": row["id"], "invoice": f"INV-{row['id']:05d}",
                "date": row["sale_date"], "total": row["total"],
                "payment_method": row["payment_method"],
            } for row in rows],
            total_spent=round(sum(float(row["total"]) for row in rows), 2),
            transactions=len(rows),
        )
    finally:
        conn.close()


@sales_bp.post("/<int:sale_id>/returns")
@login_required
def create_return(sale_id):
    """Accept an authenticated return request and restore returned units to stock."""
    from app.sales import InvalidReturnError, return_sale_item

    try:
        item_id = int(request.form.get("sale_item_id", ""))
        quantity = int(request.form.get("quantity", ""))
        return_id = return_sale_item(
            sale_id, item_id, quantity,
            request.form.get("reason", ""),
            returned_by=session.get("user_id"),
        )
    except (ValueError, TypeError, InvalidReturnError) as exc:
        return jsonify(error=str(exc)), 400
    except SaleNotFoundError as exc:
        return jsonify(error=str(exc)), 404
    return jsonify(
        message="Return recorded and stock restored.",
        return_id=return_id,
        sale_id=sale_id,
    ), 201


@sales_bp.get("/<int:sale_id>/returns")
@login_required
def list_returns(sale_id):
    """Show the return audit trail for one invoice."""
    from app.sales import get_sale_returns

    try:
        returns = get_sale_returns(sale_id)
    except SaleNotFoundError as exc:
        return jsonify(error=str(exc)), 404
    return jsonify(sale_id=sale_id, returns=returns)


@sales_bp.get("/<int:sale_id>/details.json")
@login_required
def sale_details_json(sale_id):
    """Return one complete invoice with its item and return details."""
    from app.sales import get_sale_returns

    try:
        receipt_data = get_receipt(sale_id)
        returns = get_sale_returns(sale_id)
    except SaleNotFoundError as exc:
        return jsonify(error=str(exc)), 404
    receipt_data["returns"] = returns
    receipt_data["invoice"] = f"INV-{sale_id:05d}"
    return jsonify(receipt_data)


@sales_bp.get("/export/items.csv")
@login_required
def export_sale_items_csv():
    """Export item-level sales details for product-level reconciliation."""
    import csv
    from io import StringIO

    start, end, error = _parse_report_dates()
    if error:
        return jsonify(error=error), 400
    clauses, params = [], []
    if start:
        clauses.append("s.sale_date >= ?")
        params.append(start)
    if end:
        clauses.append("s.sale_date < ?")
        params.append(end)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT s.id, s.sale_date, m.name, m.category,
                      si.quantity, si.unit_price, si.line_total
               FROM sale_items si JOIN sales s ON s.id=si.sale_id
               JOIN medicines m ON m.id=si.medicine_id"""
            + where + " ORDER BY s.sale_date DESC, s.id DESC, si.id",
            params,
        ).fetchall()
    finally:
        conn.close()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow(["Invoice", "Date", "Medicine", "Category", "Quantity", "Unit price", "Line total"])
    for row in rows:
        writer.writerow([
            f"INV-{row['id']:05d}", row["sale_date"], row["name"],
            row["category"], row["quantity"], row["unit_price"], row["line_total"],
        ])
    return Response(
        output.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sales-items.csv"},
    )


@sales_bp.get("/reports/categories")
@login_required
def sales_category_report():
    """Compare category-level units sold and revenue."""
    start, end, error = _parse_report_dates()
    if error:
        return jsonify(error=error), 400
    clauses, params = [], []
    if start:
        clauses.append("s.sale_date >= ?")
        params.append(start)
    if end:
        clauses.append("s.sale_date < ?")
        params.append(end)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT COALESCE(m.category, 'Uncategorized') AS category,
                      SUM(si.quantity) AS units_sold,
                      ROUND(SUM(si.line_total), 2) AS gross_revenue,
                      COUNT(DISTINCT s.id) AS transactions
               FROM sale_items si JOIN sales s ON s.id=si.sale_id
               JOIN medicines m ON m.id=si.medicine_id"""
            + where + " GROUP BY COALESCE(m.category, 'Uncategorized')"
            + " ORDER BY gross_revenue DESC",
            params,
        ).fetchall()
        return jsonify(categories=[dict(row) for row in rows])
    finally:
        conn.close()


@sales_bp.get("/reports/hourly")
@login_required
def sales_hourly_report():
    """Show hourly transaction and revenue patterns for the selected dates."""
    start, end, error = _parse_report_dates()
    if error:
        return jsonify(error=error), 400
    clauses, params = [], []
    if start:
        clauses.append("s.sale_date >= ?")
        params.append(start)
    if end:
        clauses.append("s.sale_date < ?")
        params.append(end)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT strftime('%H', s.sale_date) AS hour_utc,
                      COUNT(*) AS transactions, ROUND(SUM(s.total), 2) AS revenue
               FROM sales s"""
            + where + " GROUP BY strftime('%H', s.sale_date)"
            + " ORDER BY hour_utc",
            params,
        ).fetchall()
        return jsonify(hours=[dict(row) for row in rows], timezone="UTC")
    finally:
        conn.close()


@sales_bp.get("/reports/cashiers")
@login_required
def sales_cashier_report():
    """Summarize transaction count and revenue by staff member."""
    try:
        where, params = _filtered_sales()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT s.user_id, COALESCE(u.username, 'Unknown staff') AS cashier,
                      COUNT(*) AS transactions, ROUND(SUM(s.total), 2) AS revenue,
                      ROUND(AVG(s.total), 2) AS average_sale
               FROM sales s LEFT JOIN users u ON u.id=s.user_id
               LEFT JOIN sale_details sd ON sd.sale_id=s.id"""
            + where + " GROUP BY s.user_id, u.username ORDER BY revenue DESC",
            params,
        ).fetchall()
        return jsonify(cashiers=[dict(row) for row in rows])
    finally:
        conn.close()


@sales_bp.get("/reports/discounts")
@login_required
def sales_discount_report():
    """Summarize discounts granted and their share of pre-discount sales."""
    try:
        where, params = _filtered_sales()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT COUNT(*) AS transactions,
                      COALESCE(SUM(sd.discount_amount), 0) AS total_discount,
                      COALESCE(SUM(sd.subtotal), 0) AS gross_subtotal,
                      COALESCE(AVG(sd.discount_amount), 0) AS average_discount,
                      SUM(CASE WHEN COALESCE(sd.discount_amount, 0) > 0 THEN 1 ELSE 0 END)
                          AS discounted_transactions
               FROM sales s LEFT JOIN sale_details sd ON sd.sale_id=s.id"""
            + where, params,
        ).fetchone()
        result = dict(row)
        gross = float(result["gross_subtotal"] or 0)
        result["discount_rate_percent"] = (
            round(float(result["total_discount"] or 0) / gross * 100, 2) if gross else 0
        )
        return jsonify(result)
    finally:
        conn.close()


@sales_bp.get("/reports/tax")
@login_required
def sales_tax_report():
    """Summarize taxable sales and tax collected, grouped by configured rate."""
    try:
        where, params = _filtered_sales()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT COALESCE(sd.tax_rate, 0) AS tax_rate,
                      COUNT(*) AS transactions,
                      ROUND(SUM(COALESCE(sd.tax_amount, 0)), 2) AS tax_collected,
                      ROUND(SUM(COALESCE(sd.subtotal, s.total)), 2) AS subtotal
               FROM sales s LEFT JOIN sale_details sd ON sd.sale_id=s.id"""
            + where + " GROUP BY COALESCE(sd.tax_rate, 0) ORDER BY tax_rate",
            params,
        ).fetchall()
        return jsonify(rates=[dict(row) for row in rows])
    finally:
        conn.close()


@sales_bp.get("/reports/customers")
@login_required
def sales_customer_report():
    """Rank repeat customers by visits and total spend."""
    try:
        where, params = _filtered_sales()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT sd.customer_name, sd.customer_phone,
                      COUNT(*) AS transactions, ROUND(SUM(s.total), 2) AS total_spent,
                      MAX(s.sale_date) AS last_visit
               FROM sales s JOIN sale_details sd ON sd.sale_id=s.id"""
            + (where + " AND " if where else " WHERE ")
              + "(COALESCE(sd.customer_phone, '') <> '' "
              "OR COALESCE(sd.customer_name, '') <> '')"
              " GROUP BY sd.customer_name, sd.customer_phone"
              " ORDER BY total_spent DESC LIMIT 100",
            params,
        ).fetchall()
        return jsonify(customers=[dict(row) for row in rows])
    finally:
        conn.close()


@sales_bp.get("/reports/daily")
@login_required
def sales_daily_report():
    """Return daily totals for charting sales trends across a date range."""
    start, end, error = _parse_report_dates()
    if error:
        return jsonify(error=error), 400
    clauses, params = [], []
    if start:
        clauses.append("s.sale_date >= ?")
        params.append(start)
    if end:
        clauses.append("s.sale_date < ?")
        params.append(end)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = get_connection()
    try:
        rows = conn.execute(
            """SELECT date(s.sale_date) AS sale_day,
                      COUNT(*) AS transactions, ROUND(SUM(s.total), 2) AS revenue
               FROM sales s"""
            + where + " GROUP BY date(s.sale_date) ORDER BY sale_day",
            params,
        ).fetchall()
        return jsonify(days=[dict(row) for row in rows], timezone="UTC")
    finally:
        conn.close()


@sales_bp.get("/reports/returns")
@login_required
def sales_returns_report():
    """Summarize returned quantities and reasons for sales operations review."""
    start, end, error = _parse_report_dates()
    if error:
        return jsonify(error=error), 400
    clauses, params = [], []
    if start:
        clauses.append("sr.created_at >= ?")
        params.append(start)
    if end:
        clauses.append("sr.created_at < ?")
        params.append(end)
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT COUNT(*) AS return_records,
                      COALESCE(SUM(sr.quantity), 0) AS units_returned
               FROM sale_returns sr"""
            + where, params,
        ).fetchone()
        reasons = conn.execute(
            """SELECT sr.reason, COUNT(*) AS records, SUM(sr.quantity) AS units
               FROM sale_returns sr"""
            + where + " GROUP BY sr.reason ORDER BY records DESC LIMIT 20",
            params,
        ).fetchall()
        return jsonify(summary=dict(row), reasons=[dict(item) for item in reasons])
    finally:
        conn.close()


@sales_bp.get("/reports/overview")
@login_required
def sales_overview_report():
    """Provide one compact overview payload for a sales analytics dashboard."""
    try:
        where, params = _filtered_sales()
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT COUNT(*) AS transactions,
                      ROUND(COALESCE(SUM(s.total), 0), 2) AS revenue,
                      ROUND(COALESCE(AVG(s.total), 0), 2) AS average_sale,
                      COALESCE(SUM(sd.discount_amount), 0) AS discounts,
                      COALESCE(SUM(sd.tax_amount), 0) AS tax_collected,
                      COUNT(DISTINCT s.user_id) AS active_cashiers
               FROM sales s LEFT JOIN sale_details sd ON sd.sale_id=s.id"""
            + where, params,
        ).fetchone()
        return jsonify(overview=dict(row))
    finally:
        conn.close()
@sales_bp.before_request
def require_staff():
    if session.get("role") != "admin":
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        abort(403)

