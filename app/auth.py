import getpass
import os
from datetime import date, timedelta
from functools import wraps

import click
from flask import Blueprint, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from app.db import get_connection

auth_bp = Blueprint("auth", __name__)


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("auth.login"))
        return view(*args, **kwargs)

    return wrapped


def create_admin_user(username: str, password: str, role: str = "admin") -> None:
    """Create or update an initial admin account without hardcoding credentials."""
    username = (username or "").strip()
    if not username or not password:
        raise ValueError("Username and password must not be empty.")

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


@auth_bp.route("/")
@login_required
def dashboard():
    today = date.today()
    today_str = today.isoformat()
    soon_str = (today + timedelta(days=30)).isoformat()
    week_start = today - timedelta(days=6)

    conn = get_connection()
    try:
        total_medicines = conn.execute(
            "SELECT COUNT(*) FROM medicines WHERE is_active = 1"
        ).fetchone()[0]

        sales_row = conn.execute(
            """SELECT COUNT(*) AS sale_count, COALESCE(SUM(total), 0) AS total_revenue
               FROM sales WHERE date(sale_date) = ?""",
            (today_str,),
        ).fetchone()
        has_sales_today = sales_row["sale_count"] > 0
        daily_sales = sales_row["total_revenue"]

        weekly_rows = conn.execute(
            """SELECT date(sale_date) AS sale_day, COALESCE(SUM(total), 0) AS revenue,
                      COUNT(*) AS sale_count
               FROM sales
               WHERE date(sale_date) BETWEEN ? AND ?
               GROUP BY date(sale_date)""",
            (week_start.isoformat(), today_str),
        ).fetchall()
        weekly_lookup = {row["sale_day"]: row for row in weekly_rows}
        weekly_sales = []
        for offset in range(7):
            day = week_start + timedelta(days=offset)
            row = weekly_lookup.get(day.isoformat())
            weekly_sales.append({
                "label": day.strftime("%a"),
                "date": day.isoformat(),
                "revenue": float(row["revenue"]) if row else 0.0,
                "sale_count": int(row["sale_count"]) if row else 0,
            })
        max_weekly_sales = max((day["revenue"] for day in weekly_sales), default=0)

        top_medicines = conn.execute(
            """SELECT m.name, SUM(si.quantity) AS units_sold
               FROM sale_items si
               JOIN medicines m ON m.id = si.medicine_id
               JOIN sales s ON s.id = si.sale_id
               WHERE date(s.sale_date) BETWEEN ? AND ?
               GROUP BY m.id, m.name
               ORDER BY units_sold DESC, m.name ASC
               LIMIT 5""",
            (week_start.isoformat(), today_str),
        ).fetchall()

        low_stock_items = conn.execute(
            """SELECT id, name, category, quantity, reorder_level, expiry_date
               FROM medicines
               WHERE is_active = 1 AND quantity <= reorder_level
               ORDER BY quantity ASC LIMIT 8"""
        ).fetchall()

        expired_count = conn.execute(
            """SELECT COUNT(*) FROM medicines
               WHERE is_active = 1 AND expiry_date IS NOT NULL AND expiry_date < ?""",
            (today_str,),
        ).fetchone()[0]

        expiring_count = conn.execute(
            """SELECT COUNT(*) FROM medicines
               WHERE is_active = 1 AND expiry_date IS NOT NULL
               AND expiry_date >= ? AND expiry_date <= ?""",
            (today_str, soon_str),
        ).fetchone()[0]

        recent_sales = conn.execute(
            """SELECT id, sale_date, total FROM sales
               ORDER BY datetime(sale_date) DESC, id DESC LIMIT 5"""
        ).fetchall()
    finally:
        conn.close()

    return render_template(
        "dashboard.html",
        username=session.get("username"),
        role=session.get("role"),
        total_medicines=total_medicines,
        has_sales_today=has_sales_today,
        daily_sales=daily_sales,
        weekly_sales=weekly_sales,
        max_weekly_sales=max_weekly_sales,
        top_medicines=top_medicines,
        recent_sales=recent_sales,
        low_stock_items=low_stock_items,
        expiring_count=expiring_count,
        expired_count=expired_count,
    )
