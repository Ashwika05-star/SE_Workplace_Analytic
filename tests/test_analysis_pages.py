"""HR analysis pages (Phase 5): forms, running, saved results, charts, role rules."""
import json
import re

import pytest

from app_core.extensions import db
from models import AnalysisResult
from seed import seed_demo_data
from tests.conftest import login, store_sample_dataset

TYPES = ["wellbeing", "performance", "attrition", "correlation", "department"]


@pytest.fixture()
def hr_client(app, client):
    store_sample_dataset(app)
    login(client, "hr")
    return client


def _run(client, analysis_type, **fields):
    data = {"source": "historical", "survey_period": "", "department": "", "gender": "", "age_band": "",
            "job_level": "", "overtime": ""}
    data.update(fields)
    return client.post(f"/hr/analysis/{analysis_type}", data=data, follow_redirects=True)


def test_analysis_index_lists_all_types(hr_client):
    page = hr_client.get("/hr/analysis").data.decode()
    for analysis_type in TYPES:
        assert f"/hr/analysis/{analysis_type}" in page
    assert "Historical source: sample (40 records)" in page


@pytest.mark.parametrize("analysis_type", TYPES)
def test_each_analysis_runs_and_renders(app, hr_client, analysis_type):
    response = _run(hr_client, analysis_type)
    page = response.data.decode()
    assert response.status_code == 200
    assert "Results saved." in page
    assert "These results describe associations in the selected data and do not establish causation." in page
    assert "Source: Historical dataset (IBM HR, synthetic benchmark data) · n = 40" in page  # chart titles
    with app.app_context():
        saved = db.session.scalars(db.select(AnalysisResult)).all()
        assert [r.analysis_type for r in saved] == [analysis_type]
    # Chart figures are embedded as JSON for static/js/charts.js.
    figures = re.findall(r'<script type="application/json" id="chart-[^"]+-data">(.*?)</script>', page, re.S)
    assert figures and all("data" in json.loads(f) for f in figures)


def test_attrition_page_shows_rates_tests_and_reasons(hr_client):
    page = _run(hr_client, "attrition").data.decode()
    assert "Attrition rate by level" in page and "30.0%" in page  # JobSatisfaction level 1: 3 of 10
    assert "Mann-Whitney U test (two-sided)" in page
    assert "compares the two groups without assuming a normal distribution" in page  # reason shown
    assert "Adjusted p" in page


def test_filters_are_applied_and_recorded(app, hr_client):
    page = _run(hr_client, "attrition", department="Sales", overtime="yes").data.decode()
    assert "department: Sales; overtime: yes" in page
    with app.app_context():
        saved = db.session.scalar(db.select(AnalysisResult))
        assert saved.parameters["filters"] == {"department": "Sales", "overtime": "yes"}
        # In the fixture Sales rows and overtime rows are both i % 3 == 0, so 14 rows remain (< 30).
        assert saved.sample_size == 14
    assert "Inferential tests not performed: sample size (n = 14)" in page


def test_survey_source_runs_separately(app, hr_client):
    with app.app_context():
        seed_demo_data()
    page = _run(hr_client, "wellbeing", source="survey").data.decode()
    assert "Live survey data" in page and "n = 15" in page
    with app.app_context():
        saved = db.session.scalar(db.select(AnalysisResult))
        assert saved.data_source == "survey" and saved.dataset_id is None


def test_no_active_dataset_message(app, client):
    store_sample_dataset(app, active=False)
    login(client, "hr")
    page = _run(client, "attrition").data.decode()
    assert "No active dataset" in page


def test_results_history_and_404(hr_client):
    _run(hr_client, "department")
    assert b"Department" in hr_client.get("/hr/analysis/results").data
    assert hr_client.get("/hr/analysis/results/999").status_code == 404
    assert hr_client.get("/hr/analysis/unknown").status_code == 404


@pytest.mark.parametrize("role", ["employee", "admin"])
@pytest.mark.parametrize("url", ["/hr/analysis", "/hr/analysis/attrition", "/hr/analysis/results",
                                 "/hr/analysis/results/1"])
def test_analysis_pages_are_hr_only(client, role, url):
    login(client, role)
    assert client.get(url).status_code == 403


def test_plotly_served_locally(client):
    response = client.get("/static/vendor/plotly/plotly.min.js")
    assert response.status_code == 200 and b"plotly.js" in response.data[:200]
    response.close()
