from flask import Flask

from app.db import get_connection
from inventory import create_inventory_blueprint


def create_app():
    """Create the Flask application and register feature blueprints."""
    app = Flask(__name__, template_folder="../templates")
    app.register_blueprint(create_inventory_blueprint(get_connection))
    return app
