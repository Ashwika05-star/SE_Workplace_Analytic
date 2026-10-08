"""Boundary layer: Flask blueprints. Routes read the request, check the role, call a
controller and render a template — no business logic here."""
from flask import Flask


def register_blueprints(app: Flask) -> None:
    from .admin import admin_bp
    from .api import api_bp
    from .auth import auth_bp
    from .employee import employee_bp
    from .help import help_bp
    from .hr import hr_bp

    app.register_blueprint(auth_bp)
    app.register_blueprint(employee_bp, url_prefix="/employee")
    app.register_blueprint(hr_bp, url_prefix="/hr")
    app.register_blueprint(admin_bp, url_prefix="/admin")
    app.register_blueprint(api_bp, url_prefix="/api/v1")
    app.register_blueprint(help_bp)
