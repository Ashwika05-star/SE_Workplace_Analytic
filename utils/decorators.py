"""Role-based access control."""
from __future__ import annotations

from functools import wraps
from typing import Callable

from flask import abort
from flask_login import current_user

from app_core.extensions import login_manager


def role_required(*roles: str) -> Callable:
    """Allow a route only for users whose role is in `roles`.

    - Not logged in  -> redirect to the login page (Flask-Login's standard behaviour).
    - Wrong role     -> HTTP 403 Forbidden.
    Checking on the server for every route matters because hiding a sidebar link does
    not stop someone typing the URL directly.
    """

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapped(*args, **kwargs):
            if not current_user.is_authenticated:
                return login_manager.unauthorized()
            if current_user.role not in roles:
                abort(403)
            return view(*args, **kwargs)

        return wrapped

    return decorator
