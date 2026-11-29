import sqlite3
from datetime import date
from werkzeug.security import generate_password_hash

DB_NAME = "pharmacy.db"

def get_db():
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    return conn

def init_auth_and_dashboard_db():
    with get_db() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT DEFAULT 'admin'
        );
        CREATE TABLE IF NOT EXISTS medicines (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT DEFAULT '',
            unit_price REAL NOT NULL DEFAULT 0,
            quantity INTEGER NOT NULL DEFAULT 0,
            reorder_level INTEGER NOT NULL DEFAULT 10,
            expiry_date TEXT
        );
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            total REAL NOT NULL DEFAULT 0,
            sold_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """)

        if not db.execute("SELECT id FROM users WHERE username = 'admin'").fetchone():
            db.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                ("admin", generate_password_hash("admin123"), "admin"),
            )

        if not db.execute("SELECT id FROM medicines LIMIT 1").fetchone():
            db.executemany(
                "INSERT INTO medicines (name, category, unit_price, quantity, reorder_level, expiry_date) VALUES (?, ?, ?, ?, ?, ?)",
                [
                    ("Panadol Extra", "Pain Relief", 45.0, 50, 15, "2027-08-01"),
                    ("Augmentin 1g", "Antibiotic", 120.0, 5, 10, "2027-03-15"),
                    ("Cataflam 50mg", "Anti-inflammatory", 60.0, 3, 10, "2027-05-20"),
                ],
            )

        if not db.execute("SELECT id FROM sales LIMIT 1").fetchone():
            db.execute(
                "INSERT INTO sales (total, sold_at) VALUES (?, ?)",
                (210.0, date.today().isoformat()),
            )