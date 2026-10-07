"""Application configuration.

`Config` is used when running the app; `TestConfig` is used by pytest. Keeping both
in one place makes it easy to see exactly what differs during testing.
"""
from __future__ import annotations

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent


class Config:
    # SECRET_KEY signs the session cookie. Read it from the environment so a real
    # deployment never uses the dev value; the fallback keeps local setup simple.
    SECRET_KEY = os.environ.get("SECRET_KEY", "dev-only-change-me")

    SQLALCHEMY_DATABASE_URI = f"sqlite:///{BASE_DIR / 'instance' / 'app.db'}"
    SQLALCHEMY_TRACK_MODIFICATIONS = False

    # Security: the session cookie cannot be read by JavaScript (HttpOnly) and is
    # not sent on cross-site POSTs (SameSite=Lax).
    SESSION_COOKIE_HTTPONLY = True
    SESSION_COOKIE_SAMESITE = "Lax"
    REMEMBER_COOKIE_HTTPONLY = True

    # Uploads: Flask rejects any request body above 10 MB with HTTP 413.
    MAX_CONTENT_LENGTH = 10 * 1024 * 1024

    INSTANCE_DIR = BASE_DIR / "instance"
    UPLOAD_DIR = BASE_DIR / "uploads"
    REPORT_DIR = BASE_DIR / "generated_reports"
    BACKUP_DIR = BASE_DIR / "backups"

    WTF_CSRF_ENABLED = True
    TESTING = False


class TestConfig(Config):
    """In-memory database and CSRF off, so tests are fast and can post forms directly."""

    TESTING = True
    SECRET_KEY = "test-secret"
    SQLALCHEMY_DATABASE_URI = "sqlite://"
    WTF_CSRF_ENABLED = False
