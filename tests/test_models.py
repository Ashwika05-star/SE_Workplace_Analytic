"""Database constraints from Section 6 are enforced by SQLite itself."""
from datetime import date

import pytest
from sqlalchemy.exc import IntegrityError

from app_core.extensions import db
from models import (
    Employee,
    EmployeeDataset,
    PerformanceReview,
    SystemSetting,
    User,
    WellBeingSurvey,
)


def _employee():
    return db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0001"))


def _hr():
    return db.session.scalar(db.select(User).filter_by(username="hr"))


def _assert_rejected(obj):
    db.session.add(obj)
    with pytest.raises(IntegrityError):
        db.session.commit()
    db.session.rollback()


def test_foreign_keys_enforced(app):
    with app.app_context():
        _assert_rejected(Employee(employee_code="EMP-0100", full_name="X", department_id=999,
                                  job_role="R", job_level=1, date_joined=date.today()))


def test_invalid_role_rejected(app):
    with app.app_context():
        user = User(username="x", email="x@example.com", role="superuser", full_name="X")
        user.set_password("Password@1")
        _assert_rejected(user)


def test_survey_item_out_of_range_rejected(app):
    with app.app_context():
        _assert_rejected(WellBeingSurvey(employee=_employee(), survey_period="2026-Q1",
                                         environment_satisfaction=5, job_satisfaction=1,
                                         relationship_satisfaction=1, work_life_balance=1,
                                         job_involvement=1, overtime=False))


def test_one_survey_per_employee_per_period(app):
    with app.app_context():
        items = dict(environment_satisfaction=3, job_satisfaction=3, relationship_satisfaction=3,
                     work_life_balance=3, job_involvement=3, overtime=False)
        db.session.add(WellBeingSurvey(employee=_employee(), survey_period="2026-Q1", **items))
        db.session.commit()
        _assert_rejected(WellBeingSurvey(employee=_employee(), survey_period="2026-Q1", **items))


def test_performance_rating_out_of_range_rejected(app):
    with app.app_context():
        _assert_rejected(PerformanceReview(employee=_employee(), review_period="2026-Q1",
                                           rating=0, reviewed_by=_hr().id))


def test_only_one_active_dataset(app):
    with app.app_context():
        def dataset(name):
            return EmployeeDataset(name=name, original_filename="a.csv", stored_path="uploads/a.csv",
                                   uploaded_by=_hr().id, is_active=True)
        db.session.add(dataset("first"))
        db.session.commit()
        _assert_rejected(dataset("second"))


def test_next_employee_code(app):
    with app.app_context():
        # Fixture has EMP-0001..EMP-0003.
        assert Employee.next_employee_code() == "EMP-0004"


def test_default_settings_present(app):
    with app.app_context():
        assert SystemSetting.get("alpha") == "0.05"
        assert SystemSetting.get("correction_method") == "benjamini_hochberg"
        assert SystemSetting.get("min_sample_size") == "30"
        assert SystemSetting.get("min_group_size") == "5"
