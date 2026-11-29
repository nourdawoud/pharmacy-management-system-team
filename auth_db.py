from datetime import date
from werkzeug.security import generate_password_hash
from app.db import get_connection, init_db
from app import seed as medicine_seed


def setup_database():
    """Initialize shared SQL schemas (01_medicines.sql, 02_auth.sql) and seed initial data."""
    init_db()

    # 1. Seed default admin user and sample sale first, then close this connection
    with get_connection() as conn:
        if not conn.execute("SELECT id FROM users WHERE username = 'admin'").fetchone():
            conn.execute(
                "INSERT INTO users (username, password_hash, role) VALUES (?, ?, ?)",
                ("admin", generate_password_hash("admin123"), "admin"),
            )

        if not conn.execute("SELECT id FROM sales LIMIT 1").fetchone():
            admin_row = conn.execute("SELECT id FROM users WHERE username = 'admin'").fetchone()
            admin_id = admin_row["id"] if admin_row else 1
            conn.execute(
                "INSERT INTO sales (user_id, total, sold_at) VALUES (?, ?, ?)",
                (admin_id, 210.0, date.today().isoformat()),
            )
        conn.commit()

    # 2. Seed Omar's sample medicines using his own connection
    with get_connection() as conn:
        has_medicines = conn.execute("SELECT id FROM medicines LIMIT 1").fetchone() is not None

    if not has_medicines:
        if hasattr(medicine_seed, "seed"):
            medicine_seed.seed()
        elif hasattr(medicine_seed, "seed_medicines"):
            medicine_seed.seed_medicines()