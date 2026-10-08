"""PDF reports (Phase 8): HR analysis report, employee personal report, access rules."""
import base64
import re
import zlib
from pathlib import Path

import pytest

from app_core.extensions import db
from controllers.analysis_controller import AnalysisController
from controllers.report_controller import ReportController
from models import Employee, Report, User, WellBeingSurvey
from seed import seed_demo_data
from tests.conftest import PASSWORDS, login, store_sample_dataset


def pdf_text(data: bytes) -> str:
    """Decode every content stream (ReportLab uses ASCII85 + Flate) so tests can search page text."""
    text = []
    for stream in re.findall(rb"(?<!end)stream\r?\n(.*?)endstream", data, re.S):
        try:
            raw = base64.a85decode(stream.strip().removeprefix(b"<~").removesuffix(b"~>"))
            text.append(zlib.decompress(raw).decode("latin-1"))
        except (ValueError, zlib.error):
            continue  # images and other binary streams
    return "\n".join(text)


@pytest.fixture()
def saved_attrition(app):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        return AnalysisController().start_analysis("attrition", "historical", {}, hr_id).data["id"]


def _generate_hr_report(client, result_id):
    return client.post(f"/hr/analysis/results/{result_id}/report", follow_redirects=True)


# ------------------------------------------------------------- compile (unit)
def test_compile_results_and_insights_contains_required_sections(app, saved_attrition):
    with app.app_context():
        content = ReportController().compile_results_and_insights(saved_attrition, "HR Manager")
    methodology = dict(content["methodology"])
    assert methodology["Data source"].startswith("Historical dataset")
    assert methodology["Sample size (n)"] == 40
    assert methodology["Significance level α"] == 0.05
    assert "Benjamini–Hochberg" in methodology["Correction method"]
    assert "Mann-Whitney U test (two-sided)" in methodology["Tests used"]
    assert methodology["Cleaning summary"].startswith("40 rows in the file, 40 stored")
    assert content["test_rows"] and len(content["test_rows"][0]) == 7  # test, stat, raw p, adj p, effect, label
    assert any("synthetic benchmark data" in s for s in content["limitations"])
    assert any("do not establish causation" in s for s in content["limitations"])
    assert content["insights"][-1].startswith("These results describe associations")


def test_limitations_mention_limited_performance_variance(app):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        result_id = AnalysisController().start_analysis("performance", "historical", {}, hr_id).data["id"]
        content = ReportController().compile_results_and_insights(result_id, "HR Manager")
    assert any("limited variance" in s for s in content["limitations"])


# ---------------------------------------------------------------- HR report
def test_hr_report_pdf_generated_and_recorded(app, client, saved_attrition):
    login(client, "hr")
    assert b"Generate report (PDF)" in client.get(f"/hr/analysis/results/{saved_attrition}").data
    response = _generate_hr_report(client, saved_attrition)
    assert b"Report generated." in response.data
    with app.app_context():
        report = db.session.scalar(db.select(Report))
        assert report.report_type == "hr_analysis" and report.analysis_result_id == saved_attrition
        path = Path(report.file_path)
        assert path.parent == Path(app.config["REPORT_DIR"])
        report_id = report.id
    download = client.get(f"/hr/reports/{report_id}/download")
    assert download.status_code == 200 and download.mimetype == "application/pdf"
    data = download.data
    download.close()
    assert data.startswith(b"%PDF")
    text = pdf_text(data)
    for heading in ("Methodology", "Descriptive statistics", "Statistical test results", "Charts", "Insights",
                    "Limitations"):
        assert heading in text, heading


@pytest.mark.parametrize("analysis_type", ["wellbeing", "performance", "correlation", "department"])
def test_hr_report_for_every_analysis_type(app, analysis_type):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        result_id = AnalysisController().start_analysis(analysis_type, "historical", {}, hr_id).data["id"]
        result = ReportController().request_report("hr_analysis", hr_id, analysis_result_id=result_id)
        assert result.success
        assert Path(db.session.get(Report, result.data["id"]).file_path).read_bytes().startswith(b"%PDF")


# ---------------------------------------------------------- employee report
def _add_survey(app, username="employee"):
    with app.app_context():
        employee = db.session.scalar(db.select(User).filter_by(username=username)).employee
        db.session.add(WellBeingSurvey(employee_id=employee.id, survey_period="2026-Q3", environment_satisfaction=3,
                                       job_satisfaction=4, relationship_satisfaction=3, work_life_balance=2,
                                       job_involvement=3, overtime=False))
        db.session.commit()


def test_employee_personal_report(app, client):
    _add_survey(app)
    login(client, "employee")
    response = client.post("/employee/report")
    assert response.status_code == 302 and "/employee/reports/" in response.headers["Location"]
    download = client.get(response.headers["Location"])
    assert download.status_code == 200 and download.data.startswith(b"%PDF")
    text = pdf_text(download.data)
    download.close()
    assert "Personal well-being and performance report" in text and "EMP-0001" in text and "3.00" in text
    with app.app_context():
        report = db.session.scalar(db.select(Report))
        assert report.report_type == "employee_personal"
        assert report.employee_id == db.session.scalar(db.select(User).filter_by(username="employee")).employee.id


def test_employee_cannot_access_another_employees_report(app, client):
    # A second employee registers with EMP-0002 and generates a personal report.
    client.post("/register", data={"employee_code": "EMP-0002", "username": "second", "email": "second@example.com",
                                   "password": "Second@123", "confirm_password": "Second@123"})
    login(client, "second", "Second@123")
    location = client.post("/employee/report").headers["Location"]
    client.post("/logout")
    # The demo employee tries to download it.
    login(client, "employee")
    assert client.get(location).status_code == 403
    client.post("/logout")
    # HR and admin cannot download personal reports either.
    login(client, "hr")
    report_id = location.rstrip("/").split("/")[-2]
    assert client.get(f"/hr/reports/{report_id}/download").status_code == 403
    client.post("/logout")
    login(client, "admin")
    assert client.get(location).status_code == 403


def test_employee_cannot_generate_hr_report(app, client, saved_attrition):
    login(client, "employee")
    assert client.post(f"/hr/analysis/results/{saved_attrition}/report").status_code == 403
    with app.app_context():
        employee_id = db.session.scalar(db.select(User).filter_by(username="employee")).id
        assert not ReportController().request_report("hr_analysis", employee_id, saved_attrition).success


def test_hr_report_downloads_are_hr_only(app, client, saved_attrition):
    login(client, "hr")
    _generate_hr_report(client, saved_attrition)
    with app.app_context():
        report_id = db.session.scalar(db.select(Report)).id
    client.post("/logout")
    login(client, "employee")
    assert client.get(f"/hr/reports/{report_id}/download").status_code == 403
    assert client.get(f"/employee/reports/{report_id}/download").status_code == 403


def test_missing_report_is_404(client):
    login(client, "hr")
    assert client.get("/hr/reports/999/download").status_code == 404


def test_reports_page_lists_hr_reports(app, client, saved_attrition):
    login(client, "hr")
    assert b"No reports yet." in client.get("/hr/reports").data
    _generate_hr_report(client, saved_attrition)
    assert b"Download PDF" in client.get("/hr/reports").data


def test_survey_source_report(app):
    with app.app_context():
        seed_demo_data()
        hr_id = db.session.scalar(db.select(User).filter_by(username="hr")).id
        result_id = AnalysisController().start_analysis("wellbeing", "survey", {}, hr_id).data["id"]
        content = ReportController().compile_results_and_insights(result_id, "HR Manager")
        assert dict(content["methodology"])["Cleaning summary"] == "Not applicable (live survey data)."
        assert ReportController().request_report("hr_analysis", hr_id, result_id).success
