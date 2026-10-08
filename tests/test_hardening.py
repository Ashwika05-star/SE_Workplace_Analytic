"""Phase 9 hardening: edge cases (no dataset, no surveys, empty filters) and the optional
stratified analysis."""
import pytest

from app_core.extensions import db
from controllers.analysis_controller import AnalysisController
from controllers.report_controller import ReportController
from models import AnalysisResult, EmployeeDataset, SystemSetting, User
from seed import seed_demo_data
from tests.conftest import login, store_sample_dataset

EMPTY_FILTERS = {"source": "historical", "survey_period": "", "department": "", "gender": "", "age_band": "",
                 "job_level": "", "overtime": "", "stratify_factor": ""}


@pytest.fixture()
def hr_client(client):
    login(client, "hr")
    return client


def _hr_id():
    return db.session.scalar(db.select(User).filter_by(username="hr")).id


# ------------------------------------------------------------- no dataset
@pytest.mark.parametrize("analysis_type", ["wellbeing", "performance", "attrition", "correlation", "department"])
def test_every_analysis_without_dataset_gives_message_not_error(hr_client, analysis_type):
    response = hr_client.post(f"/hr/analysis/{analysis_type}", data=EMPTY_FILTERS, follow_redirects=True)
    assert response.status_code == 200 and b"No active dataset" in response.data


def test_archived_active_dataset_is_no_longer_used(app, client):
    dataset_id, _ = store_sample_dataset(app)
    login(client, "admin")
    client.post(f"/admin/repository/datasets/{dataset_id}/archive")
    client.post("/logout")
    login(client, "hr")
    assert b"Import a dataset to begin." in client.get("/hr/dashboard").data
    with app.app_context():
        assert db.session.get(EmployeeDataset, dataset_id).is_active is False


def test_analysis_pages_load_without_any_data(hr_client):
    for url in ("/hr/analysis", "/hr/analysis/attrition", "/hr/analysis/results", "/hr/reports", "/hr/employees",
                "/hr/feedback", "/hr/datasets"):
        assert hr_client.get(url).status_code == 200, url


# -------------------------------------------------------------- no surveys
@pytest.mark.parametrize("analysis_type", ["wellbeing", "performance", "attrition", "correlation", "department"])
def test_survey_source_without_responses(app, hr_client, analysis_type):
    response = hr_client.post(f"/hr/analysis/{analysis_type}", data=dict(EMPTY_FILTERS, source="survey"),
                              follow_redirects=True)
    page = response.data.decode()
    assert response.status_code == 200
    assert "No records match the selected data source and filters." in page
    assert "do not establish causation" in page
    with app.app_context():
        saved = db.session.scalar(db.select(AnalysisResult))
        assert saved.sample_size == 0 and saved.data_source == "survey"


def test_dashboard_survey_source_without_responses(hr_client):
    assert b"No survey responses for" in hr_client.get("/hr/dashboard?source=survey").data


def test_employee_dashboard_without_surveys_or_reviews(client):
    login(client, "employee")
    page = client.get("/employee/dashboard").data.decode()
    assert "Answer the survey" in page and "No reviews yet." in page
    assert client.get("/employee/performance").status_code == 200


def test_report_from_an_empty_result(app):
    with app.app_context():
        hr_id = _hr_id()
        result_id = AnalysisController().start_analysis("attrition", "survey", {}, hr_id).data["id"]
        assert ReportController().request_report("hr_analysis", hr_id, result_id).success


# ------------------------------------------------------------ filters
def test_empty_filters_use_all_rows(app, hr_client):
    store_sample_dataset(app)
    hr_client.post("/hr/analysis/attrition", data=EMPTY_FILTERS)
    with app.app_context():
        saved = db.session.scalar(db.select(AnalysisResult))
        assert saved.sample_size == 40 and saved.parameters["filters"] == {}


def test_filters_that_match_nothing(app, hr_client):
    store_sample_dataset(app)
    page = hr_client.post("/hr/analysis/department", data=dict(EMPTY_FILTERS, gender="Female", overtime="yes",
                                                                 job_level="1"), follow_redirects=True).data.decode()
    # Female = odd i, overtime = i % 3 == 0, job level 1 = i % 5 == 0  ->  only i = 15 matches.
    with app.app_context():
        saved = db.session.scalar(db.select(AnalysisResult))
        assert saved.sample_size == 1
    assert "below the configured minimum" in page or "No records match" in page


def test_invalid_source_is_rejected_by_the_form(app, hr_client):
    store_sample_dataset(app)
    response = hr_client.post("/hr/analysis/attrition", data=dict(EMPTY_FILTERS, source="both"))
    assert response.status_code == 200
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(AnalysisResult.id))) == 0


def test_survey_filters_not_available_are_reported(app, hr_client):
    with app.app_context():
        seed_demo_data()
    page = hr_client.post("/hr/analysis/wellbeing", data=dict(EMPTY_FILTERS, source="survey", gender="Female"),
                          follow_redirects=True).data.decode()
    assert "Filter &#39;gender&#39; is not available for this data source and was not applied." in page


# ------------------------------------------------------- stratified analysis
def test_stratified_attrition_by_job_level(app, hr_client):
    store_sample_dataset(app)
    with app.app_context():
        db.session.get(SystemSetting, "min_group_size").value = "2"
        db.session.commit()
    page = hr_client.post("/hr/analysis/attrition", data=dict(EMPTY_FILTERS, stratify_factor="years_at_company"),
                          follow_redirects=True).data.decode()
    assert "Stratified: Years at Company × Attrition within each Job Level" in page
    assert "Within Job Level 1:" in page
    with app.app_context():
        saved = db.session.scalar(db.select(AnalysisResult))
        strata = saved.results["stratified"]
        assert [t["level"] for t in strata["tests"]] == [1, 2, 3, 4, 5]
        assert all(t["n"] == 8 for t in strata["tests"])  # 40 rows, job level = i % 5 + 1
        assert saved.parameters["stratify_factor"] == "years_at_company"
        ok = [t for t in strata["tests"] if t["status"] == "ok"]
        assert all(t["adjusted_p"] is not None for t in ok)
        assert ReportController().request_report("hr_analysis", _hr_id(), saved.id).success


def test_stratified_groups_too_small_are_insufficient(app, hr_client):
    store_sample_dataset(app)  # default min_group_size 5: 2 leavers per level -> not tested
    hr_client.post("/hr/analysis/attrition", data=dict(EMPTY_FILTERS, stratify_factor="overtime"))
    with app.app_context():
        strata = db.session.scalar(db.select(AnalysisResult)).results["stratified"]["tests"]
        assert all(t["status"] == "insufficient_data" for t in strata)


def test_stratify_option_ignored_for_other_analyses(app):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        result = AnalysisController().start_analysis("wellbeing", "historical", {}, hr_id, stratify_factor="overtime")
        assert "stratified" not in result.data["results"]
