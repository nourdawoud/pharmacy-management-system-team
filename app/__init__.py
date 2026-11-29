from flask import Flask

from app.db import get_connection, init_db
from inventory import create_inventory_blueprint


def create_app(test_config=None):
    """Create the Flask application and register feature blueprints."""
    app = Flask(__name__, template_folder="../templates")

    if test_config:
        app.config.update(test_config)

    # Ensure the shared schema exists before any feature route accesses it.
    init_db()

    app.register_blueprint(create_inventory_blueprint(get_connection))
    return app
