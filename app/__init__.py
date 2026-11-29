import os
from flask import Flask

from app.auth import auth_bp, create_admin_command
from app.db import init_db


def create_app(test_config=None):
    template_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "templates"))
    app = Flask(__name__, template_folder=template_dir)

    if test_config:
        app.config.update(test_config)

    secret_key = app.config.get("SECRET_KEY") or os.environ.get("SECRET_KEY")
    if not secret_key:
        if app.config.get("TESTING") or os.environ.get("FLASK_DEBUG") == "1" or os.environ.get("FLASK_ENV") == "development":
            secret_key = os.urandom(24)
        else:
            raise RuntimeError(
                "SECRET_KEY environment variable is required outside development/testing."
            )

    app.config["SECRET_KEY"] = secret_key

    init_db()
    app.register_blueprint(auth_bp)
    app.cli.add_command(create_admin_command)

    return app