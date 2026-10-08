"""Shared pytest fixtures: a fresh in-memory app per test, seeded with the demo accounts."""
from datetime import date

import pytest

from app_core import create_app
from app_core.extensions import db
from config import TestConfig
from models import ROLE_EMPLOYEE, Department, Employee, User
from seed import seed_core

PASSWORDS = {"admin": "Admin@123", "hr": "Hr@12345", "employee": "Emp@12345", "inactive": "Inactive@123"}


@pytest.fixture()
def app(tmp_path):
    app = create_app(TestConfig)
    # File output goes to a per-test temporary folder, never the real backups/ or uploads/.
    app.config["BACKUP_DIR"] = tmp_path / "backups"
    app.config["UPLOAD_DIR"] = tmp_path / "uploads"
    app.config["REPORT_DIR"] = tmp_path / "reports"
    with app.app_context():
        seed_core()
        dept = db.session.scalar(db.select(Department).filter_by(name="Sales"))

        inactive = User(username="inactive", email="inactive@example.com", role=ROLE_EMPLOYEE,
                        full_name="Inactive User", is_active=False)
        inactive.set_password(PASSWORDS["inactive"])
        db.session.add(inactive)

        # EMP-0002: unused code (can register). EMP-0003: former employee (cannot register).
        db.session.add_all([
            Employee(employee_code="EMP-0002", full_name="New Starter", department=dept,
                     job_role="Analyst", job_level=1, date_joined=date(2026, 1, 5)),
            Employee(employee_code="EMP-0003", full_name="Former Employee", department=dept,
                     job_role="Analyst", job_level=1, date_joined=date(2020, 1, 5),
                     employment_status="left", exit_date=date(2024, 6, 30)),
        ])
        db.session.commit()
    # Yield OUTSIDE the app context so every test request gets its own context,
    # exactly like the real server (otherwise per-request caches leak between requests).
    yield app
    with app.app_context():
        db.drop_all()


@pytest.fixture()
def client(app):
    return app.test_client()


def login(client, username, password=None, follow_redirects=False):
    return client.post(
        "/login",
        data={"username": username, "password": password or PASSWORDS[username]},
        follow_redirects=follow_redirects,
    )


def store_sample_dataset(app, active=True):
    """Store tests/data/valid_sample.csv (40 rows) as a cleaned dataset; returns (dataset_id, hr_user_id)."""
    from pathlib import Path

    from models import EmployeeDataset, EmployeeRecord
    from utils.dataset_validation import read_csv, to_records

    with app.app_context():
        hr = db.session.scalar(db.select(User).filter_by(username="hr"))
        df, _ = read_csv(Path(__file__).resolve().parent / "data" / "valid_sample.csv")
        dataset = EmployeeDataset(name="sample", original_filename="valid_sample.csv", stored_path="x",
                                  uploaded_by=hr.id, status="cleaned", is_active=active, raw_row_count=40,
                                  clean_row_count=40, cleaning_log={"rows_before": 40, "rows_after": 40, "steps": [],
                                                                    "options_selected": []})
        db.session.add(dataset)
        db.session.flush()
        db.session.add_all(EmployeeRecord(dataset_id=dataset.id, **r) for r in to_records(df))
        db.session.commit()
        return dataset.id, hr.id
