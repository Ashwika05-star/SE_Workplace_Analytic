"""AuthenticationController — sequence diagram 1 (Login) and employee registration.

Method names are the snake_case form of the sequence-diagram messages.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional

from flask import current_app
from flask_login import login_user, logout_user
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from sqlalchemy.exc import IntegrityError

from app_core.extensions import db
from models import ROLE_ADMIN, ROLE_EMPLOYEE, ROLE_HR, Employee, User
from models._helpers import now

# Where each role lands after logging in.
ROLE_DASHBOARDS = {
    ROLE_EMPLOYEE: "employee.dashboard",
    ROLE_HR: "hr.dashboard",
    ROLE_ADMIN: "admin.dashboard",
}

# One message for "unknown user" and "wrong password" so an attacker cannot
# discover which usernames exist.
INVALID_CREDENTIALS = "Invalid username or password."


@dataclass
class AuthResult:
    """Outcome returned to the route, which only has to flash `message` and redirect.

    `user` is the user's plain-dict form (`User.to_dict()`), never the ORM object.
    """

    success: bool
    message: str
    user: Optional[dict] = None


class AuthenticationController:
    def authenticate_user(self, username: str, password: str, remember: bool = False) -> AuthResult:
        """Full login flow: validate credentials -> check active -> get role -> create session."""
        user = self.validate_credentials(username, password)
        if user is None:
            return AuthResult(False, INVALID_CREDENTIALS)
        if not user.is_active:
            return AuthResult(False, "This account has been deactivated. Please contact the administrator.")
        self.get_user_role(user)
        self.create_session(user, remember)
        return AuthResult(True, f"Welcome, {user.full_name}.", user.to_dict())

    def validate_credentials(self, username: str, password: str) -> Optional[User]:
        """Return the user if the username exists and the password matches its hash."""
        user = db.session.scalar(db.select(User).filter_by(username=username.strip()))
        if user is None or not user.check_password(password):
            return None
        return user

    def get_user_role(self, user: User) -> str:
        return user.role

    def create_session(self, user: User, remember: bool = False) -> None:
        """Log the user in (signed session cookie) and record the login time."""
        login_user(user, remember=remember)
        user.last_login = now()
        db.session.commit()

    def logout(self) -> None:
        logout_user()

    # ------------------------------------------------------- API tokens
    @staticmethod
    def _serializer() -> URLSafeTimedSerializer:
        # The salt keeps API tokens separate from Flask's session cookies, which use the same key.
        return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="api-token-v1")

    def issue_api_token(self, username: str, password: str) -> AuthResult:
        """Token login for the REST API: same credential and 'active' checks as the web login,
        but returns a signed, time-limited token instead of creating a session cookie."""
        user = self.validate_credentials(username or "", password or "")
        if user is None:
            return AuthResult(False, INVALID_CREDENTIALS)
        if not user.is_active:
            return AuthResult(False, "This account has been deactivated. Please contact the administrator.")
        token = self._serializer().dumps({"uid": user.id})
        user.last_login = now()
        db.session.commit()
        data = user.to_dict()
        data["token"] = token
        data["expires_in"] = current_app.config["API_TOKEN_MAX_AGE"]
        return AuthResult(True, "Token issued.", data)

    def verify_api_token(self, token: str) -> Optional[dict]:
        """Return the active user (as a dict) a token belongs to, or None if it is invalid,
        expired or the account was deactivated after the token was issued."""
        try:
            payload = self._serializer().loads(token, max_age=current_app.config["API_TOKEN_MAX_AGE"])
        except (SignatureExpired, BadSignature):
            return None
        user = db.session.get(User, payload.get("uid"))
        return user.to_dict() if user is not None and user.is_active else None

    @staticmethod
    def dashboard_endpoint(role: str) -> str:
        return ROLE_DASHBOARDS[role]

    def register_with_code(
        self, employee_code: str, username: str, email: str, password: str
    ) -> AuthResult:
        """Create an employee account linked to an existing Employee record.

        HR creates the Employee record first and gives the person their code. The
        code proves the person is a real employee, so no one can self-register as HR
        or admin, and each code links to exactly one account (single use).
        """
        code = employee_code.strip().upper()
        username = username.strip()
        email = email.strip().lower()

        employee = db.session.scalar(db.select(Employee).filter_by(employee_code=code))
        if employee is None:
            return AuthResult(False, "Invalid employee code. Please check the code given to you by HR.")
        if employee.user_id is not None:
            return AuthResult(False, "This employee code has already been used to register an account.")
        if employee.employment_status != "active":
            return AuthResult(False, "This employee code belongs to a former employee and cannot be used.")
        if db.session.scalar(db.select(User).filter_by(username=username)) is not None:
            return AuthResult(False, "That username is already taken.")
        if db.session.scalar(db.select(User).filter_by(email=email)) is not None:
            return AuthResult(False, "An account with that email already exists.")

        user = User(username=username, email=email, role=ROLE_EMPLOYEE, full_name=employee.full_name)
        user.set_password(password)
        employee.user = user
        db.session.add(user)
        try:
            db.session.commit()
        except IntegrityError:
            # Two people submitting at the same moment: the database UNIQUE
            # constraints are the final guard.
            db.session.rollback()
            return AuthResult(False, "Registration could not be completed. Please try again.")
        return AuthResult(True, "Registration successful. You can now log in.", user.to_dict())
