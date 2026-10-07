"""Login, logout and registration-with-code (AuthenticationController)."""
import pytest

from app_core import create_app
from app_core.extensions import db
from config import TestConfig
from models import Employee, User
from tests.conftest import login


@pytest.mark.parametrize(
    "username, dashboard",
    [("admin", "/admin/dashboard"), ("hr", "/hr/dashboard"), ("employee", "/employee/dashboard")],
)
def test_login_success_lands_on_own_dashboard(client, username, dashboard):
    response = login(client, username)
    assert response.status_code == 302
    assert response.headers["Location"].endswith(dashboard)
    page = client.get(dashboard)
    assert page.status_code == 200


def test_login_records_last_login(app, client):
    login(client, "hr")
    with app.app_context():
        assert db.session.scalar(db.select(User).filter_by(username="hr")).last_login is not None


def test_invalid_password_rejected(client):
    response = login(client, "hr", "wrong-password", follow_redirects=True)
    assert b"Invalid username or password." in response.data
    assert client.get("/hr/dashboard").status_code == 302  # still not logged in


def test_unknown_user_gets_same_message(client):
    response = login(client, "nobody", "whatever", follow_redirects=True)
    assert b"Invalid username or password." in response.data


def test_inactive_user_blocked(client):
    response = login(client, "inactive", follow_redirects=True)
    assert b"deactivated" in response.data
    assert client.get("/employee/dashboard").status_code == 302


def test_user_deactivated_mid_session_is_logged_out(app, client):
    login(client, "employee")
    assert client.get("/employee/dashboard").status_code == 200
    with app.app_context():
        db.session.scalar(db.select(User).filter_by(username="employee")).is_active = False
        db.session.commit()
    assert client.get("/employee/dashboard").status_code == 302


def test_logout(client):
    login(client, "hr")
    response = client.post("/logout", follow_redirects=True)
    assert b"You have been logged out." in response.data
    assert client.get("/hr/dashboard").status_code == 302


def test_logout_requires_post(client):
    login(client, "hr")
    assert client.get("/logout").status_code == 405


def test_logged_in_user_visiting_login_is_redirected(client):
    login(client, "admin")
    response = client.get("/login")
    assert response.status_code == 302


def test_password_stored_hashed(app):
    with app.app_context():
        user = db.session.scalar(db.select(User).filter_by(username="admin"))
        assert user.password_hash != "Admin@123"
        assert "Admin@123" not in user.password_hash
        assert user.check_password("Admin@123")
        assert not user.check_password("admin@123")


def _register(client, code, username="newstarter", email="new@example.com",
              password="Secret@123", confirm=None):
    return client.post("/register", data={
        "employee_code": code, "username": username, "email": email,
        "password": password, "confirm_password": confirm or password,
    }, follow_redirects=True)


def test_register_with_valid_code_links_employee(app, client):
    response = _register(client, "emp-0002")  # lower-case on purpose: codes are normalised
    assert b"Registration successful" in response.data
    with app.app_context():
        user = db.session.scalar(db.select(User).filter_by(username="newstarter"))
        assert user.role == "employee"
        assert user.full_name == "New Starter"
        assert user.employee.employee_code == "EMP-0002"
        assert user.password_hash != "Secret@123"
    login(client, "newstarter", "Secret@123")
    assert b"EMP-0002" in client.get("/employee/dashboard").data


def test_register_with_used_code_rejected(app, client):
    _register(client, "EMP-0002")
    response = _register(client, "EMP-0002", username="someoneelse", email="else@example.com")
    assert b"already been used" in response.data
    with app.app_context():
        assert db.session.scalar(db.select(User).filter_by(username="someoneelse")) is None


def test_register_with_invalid_code_rejected(app, client):
    response = _register(client, "EMP-9999")
    assert b"Invalid employee code" in response.data
    with app.app_context():
        assert db.session.scalar(db.select(User).filter_by(username="newstarter")) is None


def test_register_code_of_linked_seed_employee_rejected(client):
    assert b"already been used" in _register(client, "EMP-0001").data


def test_register_former_employee_rejected(client):
    assert b"former employee" in _register(client, "EMP-0003").data


def test_register_duplicate_username_rejected(client):
    assert b"username is already taken" in _register(client, "EMP-0002", username="admin").data


def test_register_duplicate_email_rejected(client):
    response = _register(client, "EMP-0002", email="HR@example.com")  # emails compared lower-case
    assert b"email already exists" in response.data


def test_register_password_mismatch_rejected(app, client):
    response = _register(client, "EMP-0002", confirm="Different@123")
    assert b"Passwords must match" in response.data
    with app.app_context():
        assert db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0002")).user_id is None


def test_register_short_password_rejected(client):
    response = _register(client, "EMP-0002", password="short")
    assert b"between 8 and 128 characters" in response.data


class CsrfOnConfig(TestConfig):
    WTF_CSRF_ENABLED = True


def test_post_without_csrf_token_rejected():
    """With CSRF switched on (as in the real app), a login POST without a token fails."""
    app = create_app(CsrfOnConfig)
    response = app.test_client().post("/login", data={"username": "x", "password": "y"})
    assert response.status_code == 400
