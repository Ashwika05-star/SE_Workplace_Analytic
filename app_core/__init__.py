"""Application factory."""
from __future__ import annotations

from flask import Flask, render_template

from config import Config

from .extensions import csrf, db, login_manager


def create_app(config_class: type = Config) -> Flask:
    """Build and configure a Flask app.

    A factory (instead of a global `app`) lets tests create an isolated app with
    `TestConfig`, and avoids circular imports between models, routes and extensions.
    """
    root = config_class.INSTANCE_DIR.parent
    app = Flask(
        __name__,
        template_folder=str(root / "templates"),
        static_folder=str(root / "static"),
        instance_path=str(config_class.INSTANCE_DIR),
    )
    app.config.from_object(config_class)

    for folder in ("INSTANCE_DIR", "UPLOAD_DIR", "REPORT_DIR", "BACKUP_DIR"):
        app.config[folder].mkdir(parents=True, exist_ok=True)

    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    login_manager.login_view = "auth.login"
    login_manager.login_message = "Please log in to access this page."
    login_manager.login_message_category = "warning"

    # Importing models registers every table with SQLAlchemy (and the user_loader).
    import models  # noqa: F401
    from models import SystemSetting

    from routes import register_blueprints

    register_blueprints(app)
    _register_error_handlers(app)

    @app.context_processor
    def inject_globals() -> dict:
        """Values every template needs (navbar title, readable role names)."""
        return {
            "organization_name": SystemSetting.get("organization_name", "Workplace Analytics"),
            "role_labels": {"employee": "Employee", "hr": "HR Manager", "admin": "Administrator"},
        }

    with app.app_context():
        # No migrations tool (keep it simple): create any missing tables at startup.
        db.create_all()

    return app


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(403)
    def forbidden(_error):
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        return render_template("errors/404.html"), 404

    @app.errorhandler(413)
    def too_large(_error):
        return render_template("errors/413.html"), 413

    @app.errorhandler(500)
    def server_error(_error):
        db.session.rollback()
        return render_template("errors/500.html"), 500
