"""User entity (data store D1)."""
from __future__ import annotations

from typing import Optional

from flask_login import UserMixin
from werkzeug.security import check_password_hash, generate_password_hash

from app_core.extensions import db, login_manager

from ._helpers import iso, now

ROLE_EMPLOYEE = "employee"
ROLE_HR = "hr"
ROLE_ADMIN = "admin"
ROLES = (ROLE_EMPLOYEE, ROLE_HR, ROLE_ADMIN)


class User(UserMixin, db.Model):
    __tablename__ = "users"
    __table_args__ = (
        db.CheckConstraint("role IN ('employee','hr','admin')", name="ck_users_role"),
    )

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(64), unique=True, nullable=False)
    email = db.Column(db.String(120), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    role = db.Column(db.String(20), nullable=False)
    full_name = db.Column(db.String(120), nullable=False)
    # This column overrides UserMixin.is_active, so Flask-Login itself refuses
    # to log in a deactivated user.
    is_active = db.Column(db.Boolean, nullable=False, default=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    last_login = db.Column(db.DateTime)

    # "has account" association (0..1): the Employee row this login belongs to.
    employee = db.relationship("Employee", back_populates="user", uselist=False)

    def set_password(self, password: str) -> None:
        """Store only a salted hash; the plain password is never saved.

        PBKDF2-SHA256 is named explicitly because Werkzeug's default (scrypt) is
        missing from some Python builds, including the macOS system Python.
        """
        self.password_hash = generate_password_hash(password, method="pbkdf2:sha256")

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)

    def to_dict(self) -> dict:
        """Plain data for controllers/API. Never includes the password hash."""
        return {
            "id": self.id,
            "username": self.username,
            "email": self.email,
            "role": self.role,
            "full_name": self.full_name,
            "is_active": self.is_active,
            "created_at": iso(self.created_at),
            "last_login": iso(self.last_login),
            "employee_id": self.employee.id if self.employee else None,
            "employee_code": self.employee.employee_code if self.employee else None,
        }

    def __repr__(self) -> str:
        return f"<User {self.username} ({self.role})>"


@login_manager.user_loader
def load_user(user_id: str) -> Optional[User]:
    """Called on every request to restore the logged-in user from the session.

    Returning None for a deactivated user logs them out immediately, even if they
    were deactivated while already signed in.
    """
    user = db.session.get(User, int(user_id))
    if user is None or not user.is_active:
        return None
    return user
