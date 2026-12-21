import getpass
import os
from datetime import date, timedelta
from functools import wraps
import sqlite3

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
    today_str = date.today().isoformat()
    soon_str = (date.today() + timedelta(days=30)).isoformat()

    conn = get_connection()
    try:
        total_medicines = conn.execute(
            "SELECT COUNT(*) FROM medicines WHERE is_active = 1"
        ).fetchone()[0]

        sales_row = conn.execute(
            """SELECT COUNT(*) AS sale_count, COALESCE(SUM(total), 0) AS total_revenue
               FROM sales
               WHERE date(sold_at) = ?""",
            (today_str,),
        ).fetchone()
        has_sales_today = sales_row["sale_count"] > 0
        daily_sales = sales_row["total_revenue"]

        low_stock_items = conn.execute(
            """SELECT id, name, category, quantity, reorder_level, expiry_date
               FROM medicines
               WHERE is_active = 1 AND quantity <= reorder_level
               ORDER BY quantity ASC"""
        ).fetchall()

        expiring_count = conn.execute(
            """SELECT COUNT(*) FROM medicines
               WHERE is_active = 1 AND expiry_date IS NOT NULL
               AND expiry_date <= ?""",
            (soon_str,),
        ).fetchone()[0]
    finally:
        conn.close()

    return render_template(
        "dashboard.html",
        username=session.get("username"),
        role=session.get("role"),
        total_medicines=total_medicines,
        has_sales_today=has_sales_today,
        daily_sales=daily_sales,
        low_stock_items=low_stock_items,
        expiring_count=expiring_count,
    )