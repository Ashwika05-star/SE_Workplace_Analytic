"""HR dashboard KPIs (Section 11) and employee management / reviews / feedback inbox (Phase 6)."""
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from analysis.dashboard import compute_kpis
from app_core.extensions import db
from models import Department, Employee, EmployeeFeedback, PerformanceReview, User, WellBeingSurvey
from seed import seed_demo_data
from tests.conftest import login, store_sample_dataset
from utils.dataset_validation import read_csv, to_records

DATA = Path(__file__).resolve().parent / "data"


@pytest.fixture()
def hr_client(client):
    login(client, "hr")
    return client


# --------------------------------------------------------------- KPIs (unit)
def test_dashboard_kpis_match_hand_computed_values():
    df, _ = read_csv(DATA / "valid_sample.csv")
    frame = pd.DataFrame(to_records(df))
    frame["attrition"] = frame["attrition"].astype(int)
    kpis = compute_kpis(frame)
    # 40 rows; Attrition = Yes when i % 4 == 0 -> 10; every 1–4 item cycles evenly -> mean 2.5;
    # PerformanceRating = 4 for 4 rows, 3 for 36 -> (36·3 + 4·4) / 40 = 3.1
    assert kpis == {
        "total_employees": 40, "attrition_count": 10, "attrition_rate": 25.0,
        "mean_job_satisfaction": 2.5, "mean_environment_satisfaction": 2.5, "mean_work_life_balance": 2.5,
        "mean_job_involvement": 2.5, "mean_performance_rating": 3.1,
    }


# -------------------------------------------------------------- dashboard
def test_dashboard_empty_state_without_dataset(hr_client):
    page = hr_client.get("/hr/dashboard").data.decode()
    assert "Import a dataset to begin." in page
    assert "/hr/datasets/upload" in page


def test_dashboard_shows_kpis_and_charts(app, hr_client):
    store_sample_dataset(app)
    page = hr_client.get("/hr/dashboard").data.decode()
    assert "Total employees" in page and ">40<" in page
    assert "25.0%" in page and "3.10" in page
    for chart in ("dash-attrition", "dash-satisfaction", "dash-department"):
        assert f'id="{chart}-data"' in page
    assert "Source: Historical dataset (IBM HR, synthetic benchmark data) · n = 40" in page


def test_dashboard_department_filter(app, hr_client):
    store_sample_dataset(app)
    page = hr_client.get("/hr/dashboard?department=Sales").data.decode()
    assert "n = 14" in page


def test_dashboard_survey_source_and_privacy(app, hr_client):
    with app.app_context():
        seed_demo_data()
    page = hr_client.get("/hr/dashboard?source=survey").data.decode()
    assert "Live survey data" in page and "n = 15" in page
    # Each live department has fewer than 5 respondents, so its attrition rate is hidden.
    assert "insufficient responses" in page


def test_dashboard_survey_hidden_below_min_group_size(app, hr_client):
    with app.app_context():
        seed_demo_data()
        employee = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0004"))
        dept_name = employee.department.name
    page = hr_client.get(f"/hr/dashboard?source=survey&department={dept_name}").data.decode()
    assert "Insufficient responses: fewer than 5 survey responses match" in page


# -------------------------------------------------------------- employees
def _new_employee(client, **overrides):
    with client.application.app_context():
        dept_id = db.session.scalar(db.select(Department).filter_by(name="Operations")).id
    data = {"full_name": "Asha Rao", "department_id": dept_id, "job_role": "Analyst", "job_level": 2,
            "date_joined": "2025-02-01"}
    data.update(overrides)
    return client.post("/hr/employees/new", data=data, follow_redirects=True)


def test_add_employee_generates_code_that_can_register(app, client):
    login(client, "hr")
    page = _new_employee(client).data.decode()
    assert "added with code EMP-0004" in page  # fixture already has EMP-0001..0003
    client.post("/logout")
    response = client.post("/register", data={"employee_code": "EMP-0004", "username": "asha",
                                              "email": "asha@example.com", "password": "Secret@123",
                                              "confirm_password": "Secret@123"}, follow_redirects=True)
    assert b"Registration successful" in response.data


def test_add_employee_validation(hr_client):
    future = (date.today().replace(year=date.today().year + 1)).isoformat()
    assert b"cannot be in the future" in _new_employee(hr_client, date_joined=future).data


def test_update_employee_mark_left_requires_exit_date(app, hr_client):
    _new_employee(hr_client)
    with app.app_context():
        emp = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0004"))
        emp_id, dept_id = emp.id, emp.department_id
    base = {"full_name": "Asha Rao", "department_id": dept_id, "job_role": "Senior Analyst", "job_level": 3,
            "date_joined": "2025-02-01", "employment_status": "left", "exit_date": ""}
    assert b"An exit date is required" in hr_client.post(f"/hr/employees/{emp_id}/edit", data=base,
                                                          follow_redirects=True).data
    response = hr_client.post(f"/hr/employees/{emp_id}/edit", data=dict(base, exit_date="2026-06-30"),
                              follow_redirects=True)
    assert b"updated" in response.data
    with app.app_context():
        emp = db.session.get(Employee, emp_id)
        assert emp.employment_status == "left" and emp.exit_date == date(2026, 6, 30) and emp.job_level == 3


def test_delete_only_unused_employee_records(app, hr_client):
    _new_employee(hr_client)
    with app.app_context():
        new_id = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0004")).id
        linked_id = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0001")).id
    response = hr_client.post(f"/hr/employees/{linked_id}/delete", follow_redirects=True)
    assert b"Cannot delete EMP-0001: it has an account" in response.data
    response = hr_client.post(f"/hr/employees/{new_id}/delete", follow_redirects=True)
    assert b"Employee EMP-0004 deleted." in response.data


def test_add_performance_review_and_duplicate_period(app, hr_client):
    with app.app_context():
        emp_id = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0001")).id
    url = f"/hr/employees/{emp_id}/reviews"
    assert b"Review for 2026-Q3 saved." in hr_client.post(url, data={"review_period": "2026-q3", "rating": 3,
                                                                     "comments": "Solid"}, follow_redirects=True).data
    assert b"already has a review for 2026-Q3" in hr_client.post(url, data={"review_period": "2026-Q3", "rating": 4},
                                                                 follow_redirects=True).data
    assert b"must look like 2026-Q4" in hr_client.post(url, data={"review_period": "Q3-2026", "rating": 4},
                                                       follow_redirects=True).data
    with app.app_context():
        reviews = db.session.scalars(db.select(PerformanceReview).filter_by(employee_id=emp_id)).all()
        assert [(r.review_period, r.rating) for r in reviews] == [("2026-Q3", 3)]
        assert reviews[0].reviewed_by == db.session.scalar(db.select(User).filter_by(username="hr")).id


def test_employee_detail_hides_individual_survey_answers(app, hr_client):
    with app.app_context():
        emp = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0001"))
        db.session.add(WellBeingSurvey(employee_id=emp.id, survey_period="2026-Q1", environment_satisfaction=1,
                                       job_satisfaction=2, relationship_satisfaction=3, work_life_balance=4,
                                       job_involvement=1, overtime=True))
        db.session.commit()
        emp_id = emp.id
    page = hr_client.get(f"/hr/employees/{emp_id}").data.decode()
    assert "2026-Q1" in page and "Individual survey answers are confidential" in page
    assert "Job Satisfaction" not in page


def test_feedback_inbox_mark_reviewed(app, hr_client):
    with app.app_context():
        emp = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0001"))
        item = EmployeeFeedback(employee_id=emp.id, category="Workload", message="Too many meetings.")
        db.session.add(item)
        db.session.commit()
        item_id = item.id
    assert b"Too many meetings." in hr_client.get("/hr/feedback?status=new").data
    assert b"Feedback marked as reviewed." in hr_client.post(f"/hr/feedback/{item_id}/reviewed",
                                                             follow_redirects=True).data
    assert b"Too many meetings." not in hr_client.get("/hr/feedback?status=new").data
    with app.app_context():
        assert db.session.get(EmployeeFeedback, item_id).status == "reviewed"


@pytest.mark.parametrize("role", ["employee", "admin"])
@pytest.mark.parametrize("url", ["/hr/dashboard", "/hr/employees", "/hr/employees/new", "/hr/employees/1",
                                 "/hr/employees/1/edit", "/hr/feedback"])
def test_hr_pages_forbidden_for_other_roles(client, role, url):
    login(client, role)
    assert client.get(url).status_code == 403
