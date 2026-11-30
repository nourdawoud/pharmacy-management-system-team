import tempfile
import unittest
from pathlib import Path

from app import db


class DatabaseTestCase(unittest.TestCase):
    """Gives every test its own empty database, so tests never touch pharmacy.db."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        original_path = db.DB_PATH
        self.addCleanup(setattr, db, "DB_PATH", original_path)
        db.DB_PATH = Path(tmp.name) / "test.db"
        db.init_db()

    @staticmethod
    def valid(**overrides):
        data = {"name": "Panadol", "category": "Painkillers", "price": "25.5"}
        data.update(overrides)
        return data

    @staticmethod
    def run_sql(sql, params=()):
        conn = db.get_connection()
        try:
            rows = conn.execute(sql, params).fetchall()
            conn.commit()
            return rows
        finally:
            conn.close()
