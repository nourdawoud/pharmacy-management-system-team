"""Application factory for the integrated Pharmacy Management System."""
import os
from pathlib import Path

from flask import Flask, redirect, session, url_for
from flask_wtf.csrf import CSRFProtect

from app.db import init_db, get_connection
from app.auth import auth_bp, create_admin_command
from app.medicine_views import create_medicines_blueprint
from app.sales_routes import sales_bp
from app.supplier_routes import supplier_bp
from inventory import create_inventory_blueprint

csrf = CSRFProtect()


def create_app(test_config=None):
    project_root = Path(__file__).resolve().parent.parent
    app = Flask(
        __name__,
        template_folder=str(project_root / "templates"),
        static_folder=str(project_root / "static"),
        static_url_path="/static",
    )
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY"),
        WTF_CSRF_ENABLED=True,
        SALES_TAX_RATE=14.0,
        CURRENCY="EGP",
    )
    if test_config:
        app.config.update(test_config)
    if app.testing and "WTF_CSRF_ENABLED" not in (test_config or {}):
        app.config["WTF_CSRF_ENABLED"] = False

    if not app.config.get("SECRET_KEY"):
        if app.config.get("TESTING") or os.environ.get("FLASK_DEBUG") == "1" or os.environ.get("FLASK_ENV") == "development":
            app.config["SECRET_KEY"] = "local-development-only-change-me"
        else:
            raise RuntimeError("Set SECRET_KEY in the environment before running the application.")

    csrf.init_app(app)
    init_db()
    app.register_blueprint(auth_bp)
    app.register_blueprint(create_medicines_blueprint())
    app.register_blueprint(create_inventory_blueprint(get_connection))
    app.register_blueprint(sales_bp)
    app.register_blueprint(supplier_bp)
    app.cli.add_command(create_admin_command)

    @app.context_processor
    def inject_layout_context():
        return {
            "app_name": "PharmaSys",
            "branch_name": "Main branch",
            "user_name": session.get("username", "Pharmacist"),
            "user_role": session.get("role", "Pharmacy staff"),
            "currency": app.config["CURRENCY"],
            "nav_urls": {
                "dashboard": url_for("auth.dashboard"),
                "medicines": url_for("medicines.list_page"),
                "inventory": url_for("inventory.inventory_page"),
                "sales": url_for("sales.sales_page"),
                "procurement": url_for("suppliers.index"),
                "inventory_add": url_for("medicines.create_page"),
            },
            "search_action": url_for("medicines.list_page"),
            "notification_count": 0,
        }

    @app.get("/home")
    def home():
        return redirect(url_for("auth.dashboard"))

    return app
