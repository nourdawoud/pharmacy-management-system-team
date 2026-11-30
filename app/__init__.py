"""Application factory for the integrated Pharmacy Management System."""
import os
from pathlib import Path

from flask import Flask, redirect, url_for

from app.db import init_db, get_connection
from app.auth import auth_bp, create_admin_command
from app.medicine_views import create_medicines_blueprint
from app.sales_routes import sales_bp
from inventory import create_inventory_blueprint


def create_app(test_config=None):
    template_dir = Path(__file__).resolve().parent.parent / "templates"
    app = Flask(__name__, template_folder=str(template_dir))
    app.config.from_mapping(SECRET_KEY=os.environ.get("SECRET_KEY"))
    if test_config:
        app.config.update(test_config)

    if not app.config.get("SECRET_KEY"):
        if app.config.get("TESTING") or os.environ.get("FLASK_DEBUG") == "1" or os.environ.get("FLASK_ENV") == "development":
            app.config["SECRET_KEY"] = "local-development-only-change-me"
        else:
            raise RuntimeError("Set SECRET_KEY in the environment before running the application.")

    # Omar's app/db.py and app/sql/01_medicines.sql remain the shared DB foundation.
    init_db()

    app.register_blueprint(auth_bp)
    app.register_blueprint(create_medicines_blueprint())
    app.register_blueprint(create_inventory_blueprint(get_connection))
    app.register_blueprint(sales_bp)
    app.cli.add_command(create_admin_command)

    @app.get("/home")
    def home():
        return redirect(url_for("auth.dashboard"))

    return app
