import os
import sqlite3
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
# Render persistent disks are mounted outside the application directory.
# Keep the existing local default so development and tests remain unchanged.
DB_PATH = Path(os.environ.get("DATABASE_PATH", str(BASE_DIR / "pharmacy.db"))).expanduser()
SQL_DIR = Path(__file__).resolve().parent / "sql"


def get_connection():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row          # lets you use row["name"]
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Run every .sql file in app/sql/ in order. Safe to run many times."""
    conn = get_connection()
    try:
        for sql_file in sorted(SQL_DIR.glob("*.sql")):
            conn.executescript(sql_file.read_text(encoding="utf-8"))
        conn.commit()
    finally:
        conn.close()
