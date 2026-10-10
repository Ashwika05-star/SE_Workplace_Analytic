"""Application factory."""
from __future__ import annotations

from datetime import datetime

from flask import Flask, jsonify, render_template, request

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

    _register_template_filters(app)

    @app.context_processor
    def inject_globals() -> dict:
        """Values every template needs (navbar title, readable role names)."""
        from flask import request
        from flask_login import current_user

        from utils.navigation import navigation_for

        role = current_user.role if current_user.is_authenticated else None
        return {
            "organization_name": SystemSetting.get("organization_name", "Workplace Analytics"),
            "role_labels": {"employee": "Employee", "hr": "HR Manager", "admin": "Administrator"},
            "nav": navigation_for(role, request.endpoint),
        }

    with app.app_context():
        # No migrations tool (keep it simple): create any missing tables at startup, then apply
        # the few in-place upgrades older databases need (see app_core/migrations.py).
        db.create_all()
        from .migrations import upgrade_schema

        upgrade_schema(db.engine)

    return app


def _register_template_filters(app: Flask) -> None:
    """Display-only formatting. Controllers hand templates ISO strings and raw numbers."""

    @app.template_filter("dt")
    def format_datetime(value, fmt: str = "%Y-%m-%d %H:%M") -> str:
        if not value:
            return "—"
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        return value.strftime(fmt)

    @app.template_filter("num")
    def format_number(value, digits: int = 2) -> str:
        if value is None:
            return "—"
        if isinstance(value, float):
            return f"{value:.{digits}f}"
        return str(value)

    @app.template_filter("themed")
    def themed_figure(figure):
        """Attach the current chart theme to a (possibly older) saved figure; data is untouched."""
        from analysis.visualization import refresh_theme
        return refresh_theme(figure)

    @app.template_filter("initials")
    def initials(name) -> str:
        parts = [p for p in str(name or "").split() if p]
        return "".join(p[0] for p in parts[:2]).upper() or "?"

    @app.template_filter("insight_kind")
    def insight_kind(sentence: str) -> str:
        """Display category of a generated insight sentence: significant / not-significant / note.
        Presentation only — the sentence text itself is never changed."""
        text = str(sentence)
        if "No statistically significant" in text or "do not show a clear relationship" in text \
                or "not tested" in text or "no statistically significant difference" in text:
            return "not-significant"
        if "showed a" in text or "reported lower" in text or "reported higher" in text or "had lower" in text \
                or "had higher" in text or "differ significantly" in text or text.startswith("Yes, in this data"):
            return "significant"
        return "note"

    @app.template_filter("insight_effect")
    def insight_effect(sentence: str):
        """The effect-size label mentioned in a sentence (for its badge), or None."""
        import re

        match = re.search(r"\b(negligible|small|medium|large)\b", str(sentence))
        return match.group(1) if match else None

    @app.template_filter("pval")
    def format_p_value(value) -> str:
        """p-values: 3 decimals, and '< 0.001' instead of 0.000 (never claim p is zero)."""
        if value is None:
            return "—"
        return "< 0.001" if value < 0.001 else f"{value:.3f}"


def _wants_json() -> bool:
    """API clients get JSON errors; browsers get the friendly HTML pages."""
    return request.path.startswith("/api/")


def _register_error_handlers(app: Flask) -> None:
    @app.errorhandler(403)
    def forbidden(_error):
        if _wants_json():
            return jsonify({"error": "Forbidden for your role."}), 403
        return render_template("errors/403.html"), 403

    @app.errorhandler(404)
    def not_found(_error):
        if _wants_json():
            return jsonify({"error": "Not found."}), 404
        return render_template("errors/404.html"), 404

    @app.errorhandler(405)
    def method_not_allowed(_error):
        if _wants_json():
            return jsonify({"error": "Method not allowed."}), 405
        return render_template("errors/404.html"), 405

    @app.errorhandler(413)
    def too_large(_error):
        if _wants_json():
            return jsonify({"error": "File too large (limit 10 MB)."}), 413
        return render_template("errors/413.html"), 413

    @app.errorhandler(500)
    def server_error(_error):
        db.session.rollback()
        if _wants_json():
            return jsonify({"error": "Internal server error."}), 500
        return render_template("errors/500.html"), 500
