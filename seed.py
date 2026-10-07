"""Create demo accounts, live departments and default settings.

Usage:
    python seed.py              # accounts + departments + settings
    python seed.py --demo-data  # also ~15 DEMONSTRATION employees with surveys and reviews

Safe to run more than once: existing rows are left untouched (nothing is overwritten).
The demo survey data is for demonstrating the app only — it is NOT research data.
"""
from __future__ import annotations

import argparse
import random
from datetime import date

from app_core import create_app
from app_core.extensions import db
from models import (
    ROLE_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_HR,
    WELLBEING_ITEMS,
    Department,
    Employee,
    PerformanceReview,
    SystemSetting,
    User,
    WellBeingSurvey,
)

DEPARTMENTS = ["Engineering", "Sales", "Operations", "Human Resources"]

DEMO_ACCOUNTS = [
    # (username, password, role, full_name, email)
    ("admin", "Admin@123", ROLE_ADMIN, "System Administrator", "admin@example.com"),
    ("hr", "Hr@12345", ROLE_HR, "HR Manager", "hr@example.com"),
    ("employee", "Emp@12345", ROLE_EMPLOYEE, "Demo Employee 01", "employee@example.com"),
]

DEMO_EMPLOYEE_COUNT = 15
DEMO_LABEL = "Demo Employee"  # every demo record is visibly labeled by its name


def _get_or_create_department(name: str) -> Department:
    dept = db.session.scalar(db.select(Department).filter_by(name=name))
    if dept is None:
        dept = Department(name=name, description=f"{name} department")
        db.session.add(dept)
        db.session.flush()
    return dept


def seed_core() -> dict:
    """Departments, settings, the three demo accounts, and EMP-0001 linked to `employee`."""
    created = {"departments": 0, "users": 0, "employees": 0}
    created["settings"] = SystemSetting.ensure_defaults()

    for name in DEPARTMENTS:
        if db.session.scalar(db.select(Department).filter_by(name=name)) is None:
            _get_or_create_department(name)
            created["departments"] += 1

    for username, password, role, full_name, email in DEMO_ACCOUNTS:
        if db.session.scalar(db.select(User).filter_by(username=username)) is None:
            user = User(username=username, email=email, role=role, full_name=full_name)
            user.set_password(password)
            db.session.add(user)
            created["users"] += 1
    db.session.flush()

    # The demo employee account is linked to employee code EMP-0001.
    if db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0001")) is None:
        db.session.add(
            Employee(
                employee_code="EMP-0001",
                user=db.session.scalar(db.select(User).filter_by(username="employee")),
                full_name="Demo Employee 01",
                department=_get_or_create_department("Engineering"),
                job_role="Software Developer",
                job_level=2,
                date_joined=date(2023, 3, 1),
                employment_status="active",
            )
        )
        created["employees"] += 1

    db.session.commit()
    return created


def _previous_period(period: str) -> str:
    year, quarter = int(period[:4]), int(period[-1])
    return f"{year - 1}-Q4" if quarter == 1 else f"{year}-Q{quarter - 1}"


def seed_demo_data(rng_seed: int = 42) -> dict:
    """~15 labeled demonstration employees (no accounts) with two periods of surveys
    and one performance review each.

    They have no login accounts, so their codes (EMP-0002 ...) can be used to try the
    registration page. A fixed random seed makes the demo data identical on every run.
    """
    if db.session.scalar(db.select(Employee).filter(Employee.full_name.like(f"{DEMO_LABEL} %"),
                                                     Employee.employee_code != "EMP-0001")):
        return {"employees": 0, "surveys": 0, "reviews": 0}

    rng = random.Random(rng_seed)
    hr_user = db.session.scalar(db.select(User).filter_by(username="hr"))
    departments = [_get_or_create_department(name) for name in DEPARTMENTS]
    current = SystemSetting.get("current_survey_period")
    periods = [_previous_period(current), current]
    roles = ["Analyst", "Specialist", "Coordinator", "Team Lead", "Associate"]
    counts = {"employees": 0, "surveys": 0, "reviews": 0}

    for i in range(DEMO_EMPLOYEE_COUNT):
        employee = Employee(
            employee_code=Employee.next_employee_code(),
            full_name=f"{DEMO_LABEL} {i + 2:02d}",
            department=departments[i % len(departments)],
            job_role=rng.choice(roles),
            job_level=rng.randint(1, 4),
            date_joined=date(rng.randint(2016, 2025), rng.randint(1, 12), 1),
            employment_status="active",
        )
        db.session.add(employee)
        db.session.flush()  # so next_employee_code() sees this code on the next loop
        counts["employees"] += 1

        for period in periods:
            answers = {item: rng.randint(1, 4) for item in WELLBEING_ITEMS}
            db.session.add(
                WellBeingSurvey(employee=employee, survey_period=period,
                                overtime=rng.random() < 0.3, **answers)
            )
            counts["surveys"] += 1

        db.session.add(
            PerformanceReview(employee=employee, review_period=periods[0],
                              rating=rng.randint(2, 4), reviewed_by=hr_user.id,
                              comments="Demonstration review.")
        )
        counts["reviews"] += 1

    db.session.commit()
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo-data", action="store_true",
                        help="add labeled demonstration employees, surveys and reviews")
    args = parser.parse_args()

    app = create_app()
    with app.app_context():
        print("Core seed:", seed_core())
        if args.demo_data:
            print("Demo data (demonstration only, not research data):", seed_demo_data())


if __name__ == "__main__":
    main()
