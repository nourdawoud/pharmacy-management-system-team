import os

from flask import Flask, redirect, url_for

from app.db import init_db
from app.medicine_views import create_medicines_blueprint


def create_app(test_config=None):
    """Create the Flask application and register every feature's blueprint.

    This is the only Flask app in the project. Each feature adds one
    ``register_blueprint`` line below instead of creating its own app.
    """
    app = Flask(__name__)
    app.config.from_mapping(
        # Needed for flash messages. Set SECRET_KEY in the environment for real use.
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-me"),
    )
    if test_config:
        app.config.update(test_config)

    init_db()   # creates any missing tables; safe to run on every start

    app.register_blueprint(create_medicines_blueprint())

    @app.get("/")
    def index():
        return redirect(url_for("medicines.list_page"))

    return app
