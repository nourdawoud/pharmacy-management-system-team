import getpass
import os
from datetime import date, datetime, timedelta, timezone
from functools import wraps
import sqlite3
from app.time_utils import pharmacy_today

import click
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import get_connection
from app.time_utils import PHARMACY_TIMEZONE, pharmacy_today, local_day_utc_bounds, utc_timestamp_bounds

auth_bp = Blueprint("auth", __name__)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped

ALLOWED_ROLES = ("user", "admin")


def roles_required(*roles):
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if session.get("role") not in roles:
                flash("You do not have permission to access this page.", "danger")
                return redirect(url_for("auth.dashboard"))
            return view(*args, **kwargs)

        return wrapped

    return decorator


def create_admin_user(username: str, password: str, role: str = "admin") -> None:
    """Create or update an initial admin account without hardcoding credentials."""
    username = (username or "").strip()
    if not username or not password:
        raise ValueError("Username and password must not be empty.")
    if role not in ALLOWED_ROLES:
        raise ValueError(f"Invalid role '{role}'. Must be 'user' or 'admin'.")

    conn = get_connection()
    try:
        existing = conn.execute(
            "SELECT id FROM users WHERE username = ?", (username,)
        ).fetchone()
        password_hash = generate_password_hash(password)
        if existing:
            conn.execute(
                "UPDATE users SET password_hash = ?, role = ? WHERE id = ?",
                (password_hash, role, existing["id"]),
            )
        else:
            conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username, password_hash, role),
            )
        conn.commit()
    finally:
        conn.close()


@click.command("create-admin")
def create_admin_command():
    """One-time setup command to create an initial admin user from env vars or prompt."""
    username = os.environ.get("INITIAL_ADMIN_USERNAME") or click.prompt("Admin username")
    password = os.environ.get("INITIAL_ADMIN_PASSWORD") or getpass.getpass("Admin password: ")
    create_admin_user(username, password, role="admin")
    click.echo(f"Admin user '{username}' configured successfully.")


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("auth.dashboard"))
    
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")

        conn = get_connection()
        try:
            user = conn.execute(
                "SELECT * FROM users WHERE username = ?", (username,)
            ).fetchone()
        finally:
            conn.close()

        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session["user_id"] = user["id"]
            session["username"] = user["username"]
            session["role"] = user["role"]
            return redirect(url_for("auth.dashboard"))

        flash("Invalid username or password.", "danger")

    return render_template("login.html")


@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("Logged out successfully.", "info")
    return redirect(url_for("auth.login"))

@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("auth.dashboard"))

    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        confirm_password = request.form.get("confirm_password", "")

        if len(username) < 3:
            flash("Username must be at least 3 characters.", "warning")
            return render_template("register.html")
        if len(password) < 8:
            flash("Password must be at least 8 characters.", "warning")
            return render_template("register.html")
        if password != confirm_password:
            flash("Passwords do not match.", "warning")
            return render_template("register.html")

        conn = get_connection()
        try:
            existing = conn.execute(
                "SELECT id FROM users WHERE LOWER(username) = LOWER(?)",
                (username,),
            ).fetchone()
            if existing:
                flash("Username already exists.", "danger")
                return render_template("register.html")

            password_hash = generate_password_hash(password)
            cur = conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                (username, password_hash, "user"),
            )
            conn.commit()
            user_id = cur.lastrowid
        except sqlite3.IntegrityError:
            conn.rollback()
            flash("Username already exists.", "danger")
            return render_template("register.html")
        finally:
            conn.close()

        session.clear()
        session["user_id"] = user_id
        session["username"] = username
        session["role"] = "user"
        flash("Account created.", "success")
        return redirect(url_for("auth.dashboard"))

    return render_template("register.html")


@auth_bp.route("/")
@login_required
def dashboard():
    if session.get("role") == "user":
        return _customer_dashboard(
        view=request.args.get("view", "medicines"),
        search_query=request.args.get("q", "").strip(),
    )
    
    today = pharmacy_today()
    today_str = today.isoformat()
    soon_str = (today + timedelta(days=30)).isoformat()
    week_start = today - timedelta(days=6)
    month_start = today.replace(day=1).isoformat()

    conn = get_connection()
    try:
        total_medicines = conn.execute(
            "SELECT COUNT(*) FROM medicines WHERE is_active = 1"
        ).fetchone()[0]
        today_start, today_end = local_day_utc_bounds(today)
        sales_today = conn.execute(
            "SELECT COUNT(*) AS count, COALESCE(SUM(total), 0) AS revenue "
            "FROM sales WHERE sale_date >= ? AND sale_date < ?",
            (today_start, today_end),
        ).fetchone()
        yesterday = today - timedelta(days=1)
        yesterday_start, yesterday_end = local_day_utc_bounds(yesterday)
        yesterday_sales = conn.execute(
            "SELECT COALESCE(SUM(total), 0) FROM sales "
            "WHERE sale_date >= ? AND sale_date < ?",
            (yesterday_start, yesterday_end),
        ).fetchone()[0]
        week_start_utc, today_end_utc = utc_timestamp_bounds(week_start, today + timedelta(days=1))
        weekly_rows = conn.execute(
            """SELECT sale_date, total FROM sales
               WHERE sale_date >= ? AND sale_date < ?""",
            (week_start_utc, today_end_utc),
        ).fetchall()
        weekly = {}
        for row in weekly_rows:
            raw_timestamp = row["sale_date"]
            if len(raw_timestamp) == 10:
                # Legacy/test rows may contain a date-only value; treat it as
                # an already-local calendar date rather than a UTC timestamp.
                local_day = date.fromisoformat(raw_timestamp).isoformat()
            else:
                timestamp = datetime.strptime(raw_timestamp, "%Y-%m-%d %H:%M:%S")
                local_day = timestamp.replace(tzinfo=timezone.utc).astimezone(PHARMACY_TIMEZONE).date().isoformat()
            weekly[local_day] = weekly.get(local_day, 0.0) + float(row["total"])
        sales_trend = [
            {"label": (week_start + timedelta(days=i)).strftime("%a"),
             "value": weekly.get((week_start + timedelta(days=i)).isoformat(), 0.0)}
            for i in range(7)
        ]
        low_stock_items = conn.execute(
            """SELECT id, name, category, quantity, reorder_level, expiry_date
               FROM medicines WHERE is_active = 1 AND quantity <= reorder_level
               ORDER BY quantity ASC LIMIT 8"""
        ).fetchall()
        expiring_rows = conn.execute(
            """SELECT name, batch_number AS batch, expiry_date
               FROM medicines WHERE is_active = 1 AND expiry_date IS NOT NULL
                 AND expiry_date >= ? AND expiry_date <= ?
               ORDER BY expiry_date ASC LIMIT 8""",
            (today_str, soon_str),
        ).fetchall()
        expiring_items = []
        for row in expiring_rows:
            item = dict(row)
            item["days_left"] = (date.fromisoformat(str(item["expiry_date"])[:10]) - today).days
            expiring_items.append(item)
        month_start_date = today.replace(day=1)
        month_start_utc, month_end_utc = utc_timestamp_bounds(month_start_date, today + timedelta(days=1))
        top_categories = conn.execute(
            """SELECT COALESCE(NULLIF(m.category, ''), 'Uncategorised') AS label,
                      SUM(si.quantity) AS value
               FROM sale_items si JOIN sales s ON s.id = si.sale_id
               JOIN medicines m ON m.id = si.medicine_id
               WHERE s.sale_date >= ? AND s.sale_date < ?
               GROUP BY COALESCE(NULLIF(m.category, ''), 'Uncategorised')
               ORDER BY value DESC LIMIT 5""",
            (month_start_utc, month_end_utc),
        ).fetchall()
        recent_rows = conn.execute(
            """SELECT s.id, s.sale_date, s.total,
                      COALESCE(sd.customer_name, 'Walk-in') AS customer,
                      COUNT(si.id) AS items
               FROM sales s LEFT JOIN sale_details sd ON sd.sale_id = s.id
               LEFT JOIN sale_items si ON si.sale_id = s.id
               GROUP BY s.id ORDER BY datetime(s.sale_date) DESC, s.id DESC LIMIT 8"""
        ).fetchall()
        recent_sales = [
            {"id": r["id"], "invoice": f"INV-{r['id']:05d}",
             "customer": r["customer"], "items": r["items"],
             "total": r["total"], "status": "Completed", "date": r["sale_date"]}
            for r in recent_rows
        ]
        expired_count = conn.execute(
            """SELECT COUNT(*) FROM medicines WHERE is_active = 1
               AND expiry_date IS NOT NULL AND expiry_date < ?""",
            (today_str,),
        ).fetchone()[0]
        expiring_count = conn.execute(
            """SELECT COUNT(*) FROM medicines WHERE is_active = 1
               AND expiry_date IS NOT NULL AND expiry_date >= ? AND expiry_date <= ?""",
            (today_str, soon_str),
        ).fetchone()[0]
    finally:
        conn.close()

    revenue = float(sales_today["revenue"] or 0)
    yesterday_revenue = float(yesterday_sales or 0)
    sales_delta = ((revenue - yesterday_revenue) / yesterday_revenue * 100) if yesterday_revenue else None
    return render_template(
        "dashboard.html",
        username=session.get("username"),
        role=session.get("role"),
        total_medicines=total_medicines,
        has_sales_today=sales_today["count"] > 0,
        daily_sales=revenue,
        kpis={
            "sales_today": revenue,
            "sales_delta": sales_delta,
            "orders_today": int(sales_today["count"]),
            "low_stock": len(low_stock_items),
            "expiring": int(expiring_count),
        },
        sales_trend=sales_trend,
        top_categories=[dict(r) for r in top_categories],
        low_stock_items=low_stock_items,
        expiring_items=expiring_items,
        expired_count=int(expired_count),
        expiring_count=int(expiring_count),
        recent_sales=recent_sales,
    )

def _customer_dashboard(view="medicines", search_query=""):
    cart = session.get("cart", {})  # {medicine_id_str: quantity}
    cart_count = sum(cart.values())
    conn = get_connection()
    try:
        sql = """SELECT id, name, category, price, quantity
        FROM medicines
        WHERE is_active = 1"""
        params = []
        if search_query:
            escaped = (search_query.replace("\\", "\\\\")
               .replace("%", "\\%").replace("_", "\\_"))
            like = f"%{escaped}%"
            sql += """ AND (name LIKE ? ESCAPE '\\' OR category LIKE ? ESCAPE '\\'
            OR generic_name LIKE ? ESCAPE '\\')"""
            params = [like, like, like]

        medicines = conn.execute(sql + " ORDER BY name ASC", params).fetchall()

        cart_items = []
        cart_total = 0.0
        if cart:
            ids = [int(mid) for mid in cart.keys()]
            placeholders = ",".join("?" for _ in ids)
            rows = conn.execute(
                f"SELECT id, name, category, price, quantity FROM medicines WHERE id IN ({placeholders}) AND is_active = 1",
                ids,
            ).fetchall()
            for r in rows:
                qty = int(cart.get(str(r["id"]), 0))
                if qty > 0:
                    line_total = float(r["price"]) * qty
                    cart_total += line_total
                    cart_items.append({
                        "id": r["id"],
                        "name": r["name"],
                        "category": r["category"],
                        "price": float(r["price"]),
                        "qty": qty,
                        "line_total": line_total,
                    })

        orders = conn.execute(
            """SELECT s.id, s.sale_date, s.total, COUNT(si.id) AS items
               FROM sales s
               LEFT JOIN sale_items si ON si.sale_id = s.id
               WHERE s.user_id = ?
               GROUP BY s.id
               ORDER BY datetime(s.sale_date) DESC, s.id DESC""",
            (session["user_id"],),
        ).fetchall()
    finally:
        conn.close()

    return render_template(
        "customer_dashboard.html",
        username=session.get("username"),
        view=view if view in ("medicines", "cart", "history") else "medicines",
        medicines=medicines,
        search_query=search_query,
        cart_items=cart_items,
        cart_total=cart_total,
        cart_count=cart_count,
        orders=orders,
    )


@auth_bp.route("/cart/add/<int:medicine_id>", methods=["POST"])
@login_required
def cart_add(medicine_id):
    cart = dict(session.get("cart", {}))
    key = str(medicine_id)
    cart[key] = cart.get(key, 0) + 1
    session["cart"] = cart
    flash("Added to cart.", "success")
    return redirect(url_for("auth.dashboard", view="medicines"))


@auth_bp.route("/cart/remove/<int:medicine_id>", methods=["POST"])
@login_required
def cart_remove(medicine_id):
    cart = dict(session.get("cart", {}))
    cart.pop(str(medicine_id), None)
    session["cart"] = cart
    flash("Removed from cart.", "info")
    return redirect(url_for("auth.dashboard", view="cart"))

@auth_bp.route("/cart/qty/<int:medicine_id>", methods=["POST"])
@login_required
def cart_qty(medicine_id):
    action = request.form.get("action")
    cart = dict(session.get("cart", {}))
    key = str(medicine_id)
    current = int(cart.get(key, 0))

    if action == "inc":
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT quantity FROM medicines WHERE id = ? AND is_active = 1",
                (medicine_id,),
            ).fetchone()
        finally:
            conn.close()
        stock = int(row["quantity"]) if row else 0
        if stock <= 0:
            flash("Medicine is out of stock.", "warning")
            return redirect(url_for("auth.dashboard", view="cart"))
        if current + 1 > stock:
            flash(f"Only {stock} left in stock.", "warning")
            return redirect(url_for("auth.dashboard", view="cart"))
        cart[key] = current + 1
    elif action == "dec":
        if current - 1 <= 0:
            cart.pop(key, None)
        else:
            cart[key] = current - 1

    session["cart"] = cart
    return redirect(url_for("auth.dashboard", view="cart"))

@auth_bp.route("/cart/checkout", methods=["POST"])
@login_required
def cart_checkout():
    cart = session.get("cart", {})
    if not cart:
        flash("Your cart is empty.", "warning")
        return redirect(url_for("auth.dashboard", view="cart"))

    conn = get_connection()
    try:
        ids = [int(mid) for mid in cart.keys()]
        placeholders = ",".join("?" for _ in ids)
        rows = conn.execute(
            f"SELECT id, name, price, quantity FROM medicines WHERE id IN ({placeholders}) AND is_active = 1",
            ids,
        ).fetchall()

        total = 0.0
        line_items = []
        for r in rows:
            qty = int(cart.get(str(r["id"]), 0))
            if qty <= 0:
                continue
            if r["quantity"] < qty:
                flash(f"Not enough stock for {r['name']}.", "danger")
                return redirect(url_for("auth.dashboard", view="cart"))
            subtotal = float(r["price"]) * qty
            total += subtotal
            line_items.append((r["id"], qty, float(r["price"]), subtotal))

        cur = conn.execute(
            "INSERT INTO sales (sale_date, user_id, total) VALUES (datetime('now'), ?, ?)",
            (session["user_id"], total),
        )
        sale_id = cur.lastrowid
        for med_id, qty, price, subtotal in line_items:
            conn.execute(
                "INSERT INTO sale_items (sale_id, medicine_id, quantity, unit_price, line_total) VALUES (?, ?, ?, ?, ?)",
                (sale_id, med_id, qty, price, subtotal),
            )
            conn.execute(
                "UPDATE medicines SET quantity = quantity - ? WHERE id = ?",
                (qty, med_id),
            )
        conn.commit()
    finally:
        conn.close()

    session.pop("cart", None)
    flash(f"Order INV-{sale_id:05d} placed successfully.", "success")
    return redirect(url_for("auth.dashboard", view="history"))
