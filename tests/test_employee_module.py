"""Employee module (Phase 7): survey, feedback, employee dashboard, performance summary."""
from datetime import date

import pytest

from app_core.extensions import db
from controllers.survey_controller import SurveyController
from models import Employee, EmployeeFeedback, PerformanceReview, SystemSetting, User, WellBeingSurvey
from seed import seed_demo_data
from tests.conftest import login

ANSWERS = {"environment_satisfaction": 4, "job_satisfaction": 3, "relationship_satisfaction": 2,
           "work_life_balance": 1, "job_involvement": 4, "overtime": 1}


@pytest.fixture()
def emp_client(client):
    login(client, "employee")
    return client


def _period(app):
    with app.app_context():
        return SystemSetting.get("current_survey_period")


def _emp(username="employee"):
    return db.session.scalar(db.select(User).filter_by(username=username)).employee


# ------------------------------------------------------------------ survey
def test_survey_page_shows_fixed_questions_with_scale_labels(emp_client):
    page = emp_client.get("/employee/survey").data.decode()
    assert "How satisfied are you with your job?" in page
    assert "4 — Very High" in page and "1 — Bad" in page  # satisfaction and work-life scales
    assert "Do you regularly work overtime?" in page


def test_submit_survey_stores_response_and_reports_wbi(app, emp_client):
    response = emp_client.post("/employee/survey", data=ANSWERS, follow_redirects=True)
    # WBI = (4 + 3 + 2 + 1 + 4) / 5 = 2.8 (overtime excluded)
    assert b"your Well-Being Index: 2.80" in response.data
    with app.app_context():
        saved = db.session.scalar(db.select(WellBeingSurvey))
        assert saved.survey_period == _period(app) and saved.employee_id == _emp().id
        assert saved.overtime is True and saved.wellbeing_index == 2.8


def test_survey_only_once_per_period(app, emp_client):
    emp_client.post("/employee/survey", data=ANSWERS)
    page = emp_client.post("/employee/survey", data=ANSWERS, follow_redirects=True).data.decode()
    assert "already answered the survey" in page
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(WellBeingSurvey.id))) == 1


@pytest.mark.parametrize("bad", [{"job_satisfaction": 5}, {"job_satisfaction": ""}, {"overtime": ""}])
def test_invalid_or_missing_answers_rejected(app, emp_client, bad):
    emp_client.post("/employee/survey", data=dict(ANSWERS, **bad))
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(WellBeingSurvey.id))) == 0


def test_validate_responses_unit():
    controller = SurveyController()
    assert controller.validate_responses(ANSWERS) == []
    errors = controller.validate_responses({**ANSWERS, "job_involvement": 0, "overtime": "maybe"})
    assert len(errors) == 2
    assert controller.calculate_wellbeing_score(ANSWERS) == 2.8


def test_survey_closed_when_setting_off(app, emp_client):
    with app.app_context():
        db.session.get(SystemSetting, "survey_open").value = "false"
        db.session.commit()
    assert b"The survey is currently closed." in emp_client.get("/employee/survey").data
    emp_client.post("/employee/survey", data=ANSWERS)
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(WellBeingSurvey.id))) == 0


def test_employee_who_left_cannot_answer(app, emp_client):
    with app.app_context():
        employee = _emp()
        employee.employment_status, employee.exit_date = "left", date(2026, 1, 31)
        db.session.commit()
    assert b"Only current employees can answer the survey." in emp_client.get("/employee/survey").data


# ---------------------------------------------------------------- feedback
def test_feedback_submitted_and_visible_to_hr(app, client):
    login(client, "employee")
    response = client.post("/employee/feedback", data={"category": "Workload", "message": "Deadlines are tight."},
                           follow_redirects=True)
    assert b"Your feedback was sent to HR." in response.data and b"Deadlines are tight." in response.data
    client.post("/logout")
    login(client, "hr")
    assert b"Deadlines are tight." in client.get("/hr/feedback").data


def test_feedback_validation(app, emp_client):
    emp_client.post("/employee/feedback", data={"category": "Workload", "message": "hi"})
    emp_client.post("/employee/feedback", data={"category": "Salary gossip", "message": "Something long enough"})
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(EmployeeFeedback.id))) == 0


# --------------------------------------------------------------- dashboard
def test_dashboard_before_and_after_survey(app, emp_client):
    page = emp_client.get("/employee/dashboard").data.decode()
    assert "Answer the survey" in page and "EMP-0001" in page
    emp_client.post("/employee/survey", data=ANSWERS)
    page = emp_client.get("/employee/dashboard").data.decode()
    assert "already answered" in page and "2.80" in page and "4 (Very High)" in page
    assert 'id="employee-history-data"' in page


def test_organisation_averages_hidden_below_min_group_size(app, emp_client):
    emp_client.post("/employee/survey", data=ANSWERS)
    page = emp_client.get("/employee/dashboard").data.decode()
    assert "Organisation averages are shown once at least 5 colleagues have answered" in page


def test_organisation_averages_shown_with_enough_responses(app, emp_client):
    with app.app_context():
        seed_demo_data()  # 15 demo employees answer the current period
    emp_client.post("/employee/survey", data=ANSWERS)
    page = emp_client.get("/employee/dashboard").data.decode()
    assert "Organisation mean" in page and "n = 16" in page


def test_dashboard_shows_only_own_data(app, emp_client):
    with app.app_context():
        seed_demo_data()
        other = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0002"))
        other_name = other.full_name
    page = emp_client.get("/employee/dashboard").data.decode()
    assert other_name not in page and "Demonstration review." not in page


def test_performance_summary(app, emp_client):
    with app.app_context():
        hr_id = db.session.scalar(db.select(User).filter_by(username="hr")).id
        emp_id = _emp().id
        db.session.add_all([PerformanceReview(employee_id=emp_id, review_period="2026-Q2", rating=3, reviewed_by=hr_id),
                            PerformanceReview(employee_id=emp_id, review_period="2026-Q3", rating=4, reviewed_by=hr_id,
                                              comments="Great quarter")])
        db.session.commit()
    page = emp_client.get("/employee/performance").data.decode()
    assert "Latest rating (2026-Q3)" in page and "3.50" in page and "Great quarter" in page


@pytest.mark.parametrize("role", ["hr", "admin"])
@pytest.mark.parametrize("url", ["/employee/dashboard", "/employee/survey", "/employee/feedback",
                                 "/employee/performance"])
def test_employee_pages_are_employee_only(client, role, url):
    login(client, role)
    assert client.get(url).status_code == 403
