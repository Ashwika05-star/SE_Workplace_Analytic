"""seed.py creates the documented demo accounts and is safe to run twice."""
from app_core.extensions import db
from models import Department, Employee, PerformanceReview, User, WellBeingSurvey
from seed import DEMO_EMPLOYEE_COUNT, seed_core, seed_demo_data


def test_seed_creates_demo_accounts_and_departments(app):
    with app.app_context():
        roles = {u.username: u.role for u in db.session.scalars(db.select(User))}
        assert roles["admin"] == "admin" and roles["hr"] == "hr" and roles["employee"] == "employee"
        names = set(db.session.scalars(db.select(Department.name)))
        assert {"Engineering", "Sales", "Operations", "Human Resources"} <= names
        employee = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0001"))
        assert employee.user.username == "employee"


def test_seed_is_idempotent(app):
    with app.app_context():
        assert seed_core() == {"settings": 0, "departments": 0, "users": 0, "employees": 0}


def test_demo_data_created_once(app):
    with app.app_context():
        first = seed_demo_data()
        assert first["employees"] == DEMO_EMPLOYEE_COUNT
        assert first["surveys"] == DEMO_EMPLOYEE_COUNT * 2
        assert seed_demo_data() == {"employees": 0, "surveys": 0, "reviews": 0}
        assert db.session.scalar(db.select(db.func.count(WellBeingSurvey.id))) == DEMO_EMPLOYEE_COUNT * 2
        assert db.session.scalar(db.select(db.func.count(PerformanceReview.id))) == DEMO_EMPLOYEE_COUNT
