"""Phase 11 — distinctive features: research question wizard, benchmark comparison, hotspot map,
reproducibility certificate, methodology & help, migration, API."""
import json
import re
import sqlite3
from pathlib import Path

import pandas as pd
import pytest
from scipy import stats as sp

from analysis.fingerprint import compare_results, compute_fingerprint
from analysis.insights import FORBIDDEN_PATTERNS
from analysis.questions import QUESTIONS, QuestionAnalysis
from analysis.statistical_analysis import StatisticalAnalysis
from app_core import create_app
from app_core.extensions import db
from config import Config
from controllers.analysis_controller import AnalysisController
from controllers.report_controller import ReportController
from models import AnalysisResult, EmployeeRecord, Report, SystemSetting, User
from seed import seed_core, seed_demo_data
from tests.conftest import login, store_sample_dataset
from utils.dataset_validation import read_csv, to_records

DATA = Path(__file__).resolve().parent / "data"
FORBIDDEN = re.compile("|".join(FORBIDDEN_PATTERNS), re.IGNORECASE)
FORM = {"source": "historical", "survey_period": "", "department": "", "gender": "", "age_band": "", "job_level": "",
        "overtime": "", "stratify_factor": ""}


@pytest.fixture(scope="module")
def sample():
    df, _ = read_csv(DATA / "valid_sample.csv")
    frame = pd.DataFrame(to_records(df))
    for column in ("attrition", "overtime"):
        frame[column] = frame[column].astype(int)
    return frame


def _set(name, value):
    db.session.get(SystemSetting, name).value = str(value)
    db.session.commit()


# ============================================================ question wizard
def test_twelve_questions_cover_the_four_themes():
    assert len(QUESTIONS) == 12 and len({q.id for q in QUESTIONS}) == 12
    assert {q.theme for q in QUESTIONS} == {"Well-being and attrition", "Well-being and performance",
                                           "Department differences", "Overtime"}


@pytest.mark.parametrize("question", QUESTIONS, ids=[q.id for q in QUESTIONS])
def test_every_question_is_answered_step_by_step(sample, question):
    result = QuestionAnalysis().run(sample, {"question_id": question.id})
    json.dumps(result)
    assert result["analysis_type"] == "question" and result["question"]["id"] == question.id
    assert [v["name"] for v in result["metrics"]["variables"]] == [question.x, question.y]
    assert all(v["level_text"] and v["role_text"] for v in result["metrics"]["variables"])
    assert result["tests"] and all(t["reason"] for t in result["tests"])
    assert result["answer"] and result["what_this_does_not_mean"].startswith("This is an association")
    for sentence in result["insights"] + [result["answer"], result["what_this_does_not_mean"]]:
        assert not FORBIDDEN.search(sentence), sentence
    assert result["insights"][-1].startswith("These results describe associations")


def test_attrition_item_question_runs_both_tests_as_one_family(sample):
    result = QuestionAnalysis().run(sample, {"question_id": "q01"})
    assert [t["purpose"] for t in result["tests"]] == ["ordered_trend", "any_level_difference"]
    raw = [t["p_value"] for t in result["tests"]]
    assert [t["adjusted_p"] for t in result["tests"]] == pytest.approx(StatisticalAnalysis().apply_correction(raw))
    assert any("own correction family" in n for n in result["notes"])


def test_performance_question_explains_limited_variance(sample):
    result = QuestionAnalysis().run(sample, {"question_id": "q07"})
    assert result["metrics"]["distinct_ratings"] == [3, 4]
    assert result["tests"][0]["test"] == "mann_whitney"
    assert "only two values" in result["what_this_does_not_mean"]
    assert any("very limited variance" in n for n in result["notes"])


def test_small_sample_answer_says_not_enough_data(sample):
    result = QuestionAnalysis().run(sample.head(12), {"question_id": "q06"})
    assert result["answer"].startswith("Not enough data to answer: the sample size (n = 12)")


def test_question_page_saves_and_shows_steps(app, client):
    store_sample_dataset(app)
    login(client, "hr")
    assert b"Do employees who left report different job satisfaction" in client.get("/hr/questions").data
    page = client.post("/hr/questions/q06", data=FORM, follow_redirects=True).data.decode()
    for step in ("The question", "Variables involved", "Test chosen and why", "Result", "Plain-language answer",
                 "What this does not mean"):
        assert step in page, step
    with app.app_context():
        saved = db.session.scalar(db.select(AnalysisResult))
        assert saved.analysis_type == "question" and saved.parameters["question_id"] == "q06"
        assert saved.fingerprint and len(saved.fingerprint) == 64


def test_unknown_question_is_404(client):
    login(client, "hr")
    assert client.get("/hr/questions/q99").status_code == 404


# ======================================================== migration (schema)
OLD_TABLE = """CREATE TABLE analysis_results (
    id INTEGER NOT NULL PRIMARY KEY, analysis_type VARCHAR(20) NOT NULL, data_source VARCHAR(20) NOT NULL,
    dataset_id INTEGER, parameters JSON, results JSON, insights JSON, sample_size INTEGER,
    created_by INTEGER NOT NULL, created_at DATETIME NOT NULL,
    CONSTRAINT ck_analysis_type CHECK (analysis_type IN ('wellbeing','performance','attrition','correlation','department')),
    CONSTRAINT ck_analysis_data_source CHECK (data_source IN ('historical','survey')),
    FOREIGN KEY(dataset_id) REFERENCES employee_datasets (id), FOREIGN KEY(created_by) REFERENCES users (id))"""


def test_migration_upgrades_an_old_database_and_keeps_rows(tmp_path):
    path = tmp_path / "old.db"

    class FileConfig(Config):
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{path}"
        INSTANCE_DIR = tmp_path

    app = create_app(FileConfig)
    with app.app_context():
        seed_core()
        db.engine.dispose()
    conn = sqlite3.connect(path)
    conn.execute("PRAGMA foreign_keys=OFF")
    conn.execute("DROP TABLE analysis_results")
    conn.execute(OLD_TABLE)  # the pre-Phase-11 table: no 'question', no fingerprint
    conn.execute("INSERT INTO analysis_results (id, analysis_type, data_source, created_by, created_at) "
                 "VALUES (7, 'attrition', 'historical', 1, '2026-10-08 10:00:00')")
    conn.execute("INSERT INTO reports (report_type, analysis_result_id, file_path, generated_by, created_at) "
                 "VALUES ('hr_analysis', 7, 'x.pdf', 2, '2026-10-08 10:00:00')")
    conn.commit()
    conn.close()

    app = create_app(FileConfig)  # startup runs upgrade_schema()
    conn = sqlite3.connect(path)
    sql = conn.execute("SELECT sql FROM sqlite_master WHERE name='analysis_results'").fetchone()[0]
    assert "'question'" in sql and "fingerprint" in sql
    assert conn.execute("SELECT id, analysis_type FROM analysis_results").fetchall() == [(7, "attrition")]
    assert conn.execute("SELECT analysis_result_id FROM reports").fetchall() == [(7,)]
    assert conn.execute("PRAGMA foreign_key_check").fetchall() == []
    conn.execute("INSERT INTO analysis_results (analysis_type, data_source, created_by, created_at) "
                 "VALUES ('question', 'historical', 1, '2026-10-09 10:00:00')")
    conn.close()
    with app.app_context():
        db.engine.dispose()


# ================================================= fingerprint / reproduce
def test_fingerprint_is_stored_and_depends_on_inputs(app):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        c = AnalysisController()
        first = c.start_analysis("attrition", "historical", {}, hr_id).data
        second = c.start_analysis("attrition", "historical", {}, hr_id).data
        filtered = c.start_analysis("attrition", "historical", {"department": "Sales"}, hr_id).data
        assert re.fullmatch(r"[0-9a-f]{64}", first["fingerprint"]) and first["fingerprint_short"] == first["fingerprint"][:12]
        assert first["fingerprint"] == second["fingerprint"] != filtered["fingerprint"]
        inputs = first["parameters"]["fingerprint_inputs"]
        assert inputs["dataset_row_count"] == 40 and inputs["cleaning_log_sha256"] and inputs["code_version"]
        assert compute_fingerprint(inputs) == first["fingerprint"]


def test_reproduce_exactly_even_after_settings_change(app):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        c = AnalysisController()
        saved = c.start_analysis("attrition", "historical", {}, hr_id).data
        _set("correction_method", "bonferroni")  # Reproduce must use the STORED settings
        result = c.reproduce_analysis(saved["id"])
        assert result.success and result.data["exact"] and result.data["fingerprint_match"]
        assert result.message.startswith("Reproduced exactly")


def test_reproduce_lists_differences_when_data_changed(app):
    dataset_id, hr_id = store_sample_dataset(app)
    with app.app_context():
        c = AnalysisController()
        saved = c.start_analysis("attrition", "historical", {}, hr_id).data
        db.session.delete(db.session.scalar(db.select(EmployeeRecord).filter_by(dataset_id=dataset_id)))
        db.session.commit()
        result = c.reproduce_analysis(saved["id"])
        assert not result.data["exact"] and result.data["difference_count"] > 0
        assert any(d["path"] == "results.n" and d["saved"] == 40 and d["now"] == 39 for d in result.data["differences"])
        assert "dataset_row_count" in [d["input"] for d in result.data["input_differences"]]
        assert result.message.startswith("Not reproduced exactly")


def test_compare_results_tolerance_and_missing_values():
    assert compare_results({"a": 0.1 + 0.2}, {"a": 0.3})["difference_count"] == 0
    diff = compare_results({"a": 1, "b": [1, 2]}, {"a": 2, "b": [1]})
    assert {d["path"] for d in diff["differences"]} == {"a", "b[1]"}


def test_result_page_shows_fingerprint_and_reproduce(app, client):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        saved = AnalysisController().start_analysis("department", "historical", {}, hr_id).data
    login(client, "hr")
    page = client.get(f"/hr/analysis/results/{saved['id']}").data.decode()
    assert saved["fingerprint_short"] in page and "Reproduce" in page
    page = client.post(f"/hr/analysis/results/{saved['id']}/reproduce", follow_redirects=True).data.decode()
    assert "Reproduced exactly" in page and "Every value is identical." in page


def test_pdf_methodology_contains_fingerprint(app):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        saved = AnalysisController().ask_research_question("q01", "historical", {}, hr_id).data
        content = ReportController().compile_results_and_insights(saved["id"], "HR Manager")
        methodology = dict(content["methodology"])
        assert methodology["Reproducibility fingerprint"].startswith(saved["fingerprint"])
        assert methodology["Research question"].startswith("Do employees who left")
        assert ReportController().request_report("hr_analysis", hr_id, saved["id"]).success


# ======================================================= benchmark comparison
def test_benchmark_respects_min_sample_size(app):
    store_sample_dataset(app)
    with app.app_context():
        seed_demo_data()
        b = AnalysisController().compare_with_benchmark()
    assert (b["n_survey"], b["n_historical"]) == (15, 40)
    assert b["tests"] == [] and any("below the configured minimum of 30" in n for n in b["notes"])
    assert all(f["survey"] for f in b["factors"])  # 15 >= min_group_size: distributions shown
    assert "never merged" in b["notes"][0]


def test_benchmark_tests_match_scipy_and_bh(app):
    store_sample_dataset(app)
    with app.app_context():
        seed_demo_data()
        _set("min_sample_size", 10)
        b = AnalysisController().compare_with_benchmark()
        survey, _ = AnalysisController().prepare_analysis_data("survey")
        hist, _ = AnalysisController().prepare_analysis_data("historical")
    assert [t["x"] for t in b["tests"]] == ["environment_satisfaction", "job_satisfaction", "relationship_satisfaction",
                                           "work_life_balance", "job_involvement", "overtime"]
    js = b["tests"][1]
    u, p = sp.mannwhitneyu(survey["job_satisfaction"].astype(float), hist["job_satisfaction"].astype(float),
                           alternative="two-sided")
    assert js["test"] == "mann_whitney" and js["statistic"] == pytest.approx(u) and js["p_value"] == pytest.approx(p)
    assert b["tests"][5]["test"] in ("chi_square", "fisher_exact")
    ok = [t for t in b["tests"] if t["status"] == "ok"]
    assert [t["adjusted_p"] for t in ok] == pytest.approx(StatisticalAnalysis().apply_correction([t["p_value"] for t in ok]))
    for sentence in b["insights"]:
        assert not FORBIDDEN.search(sentence)


def test_benchmark_hides_survey_below_min_group_size(app):
    store_sample_dataset(app)
    with app.app_context():
        seed_demo_data()
        _set("min_group_size", 20)
        _set("min_sample_size", 20)
        b = AnalysisController().compare_with_benchmark()
    assert all(f["survey"] is None for f in b["factors"]) and b["charts"] == []
    assert any(n.startswith("Insufficient responses") for n in b["notes"])


def test_benchmark_page(app, client):
    login(client, "hr")
    assert b"Import the IBM dataset" in client.get("/hr/benchmark").data
    store_sample_dataset(app)
    with app.app_context():
        seed_demo_data()
    page = client.get("/hr/benchmark").data.decode()
    assert "Distributions side by side" in page and "two separate samples" in page


# ============================================================== hotspots
def test_hotspot_percentages_and_hidden_cells(app):
    store_sample_dataset(app)
    with app.app_context():
        h = AnalysisController().wellbeing_hotspots("historical")
    sales = next(r for r in h["rows"] if r["department"] == "Sales")
    js = next(c for c in sales["cells"] if c["factor"] == "job_satisfaction")
    # Sales rows are i % 3 == 0 (14 rows); JobSatisfaction <= 2 when i < 20 -> i = 0, 3, ..., 18 -> 7 of 14.
    assert (sales["n"], js["n"], js["percent"], js["hidden"]) == (14, 14, 50.0, False)
    overtime = next(c for c in sales["cells"] if c["factor"] == "overtime")
    assert overtime["percent"] == 100.0  # overtime is also i % 3 == 0 in the fixture
    assert h["label"] == "Descriptive — not a prediction." and h["figure"]
    assert "not a prediction" in h["contrast"]["overtime"]["text"]
    with app.app_context():
        _set("min_group_size", 15)
        h = AnalysisController().wellbeing_hotspots("historical")
    assert all(c["hidden"] and c["percent"] is None for r in h["rows"] for c in r["cells"])


def test_hotspot_page_links_to_attrition_result(app, client):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        result_id = AnalysisController().start_analysis("attrition", "historical", {}, hr_id).data["id"]
    login(client, "hr")
    page = client.get("/hr/hotspots").data.decode()
    assert "Descriptive — not a prediction." in page
    assert f"/hr/analysis/results/{result_id}#factor-job_satisfaction" in page
    assert 'id="factor-job_satisfaction"' in client.get(f"/hr/analysis/results/{result_id}").data.decode()


def test_hotspot_survey_source_hides_small_departments(app, client):
    with app.app_context():
        seed_demo_data()
    login(client, "hr")
    page = client.get("/hr/hotspots?source=survey").data.decode()
    assert "Live survey data" in page and "hidden" in page  # every live department has < 5 respondents


# ======================================================= methodology & help
@pytest.mark.parametrize("role, full", [("hr", True), ("employee", False), ("admin", False)])
def test_methodology_page_for_every_role(app, client, role, full):
    store_sample_dataset(app)
    login(client, role)
    page = client.get("/help").data.decode()
    assert "synthetic benchmark data" in page and "Two sources, never merged" in page
    assert 'id="term-adjusted-p"' in page and 'id="term-cramers-v"' in page
    assert "with 40 stored records" in page  # computed from the database
    assert ("How the statistics work" in page) is full


def test_methodology_requires_login(client):
    assert client.get("/help").status_code == 302


def test_result_pages_have_glossary_links(app, client):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        result_id = AnalysisController().start_analysis("attrition", "historical", {}, hr_id).data["id"]
    login(client, "hr")
    page = client.get(f"/hr/analysis/results/{result_id}").data.decode()
    for term in ("p-value", "adjusted-p", "effect-size", "fingerprint"):
        assert f'href="/help#term-{term}"' in page, term


# =================================================================== RBAC
@pytest.mark.parametrize("role", ["employee", "admin"])
@pytest.mark.parametrize("url", ["/hr/questions", "/hr/questions/q01", "/hr/benchmark", "/hr/hotspots"])
def test_phase11_hr_pages_are_hr_only(client, role, url):
    login(client, role)
    assert client.get(url).status_code == 403


# =================================================================== API
def _token(client, username, password):
    return {"Authorization": "Bearer " + client.post("/api/v1/auth/token",
                                                     json={"username": username, "password": password}).json["token"]}


def test_phase11_api_endpoints(app, client):
    store_sample_dataset(app)
    hr = _token(client, "hr", "Hr@12345")
    assert len(client.get("/api/v1/questions", headers=hr).json["questions"]) == 12
    asked = client.post("/api/v1/questions/q06", headers=hr, json={"source": "historical"})
    assert asked.status_code == 201 and asked.json["data"]["analysis_type"] == "question"
    reproduced = client.post(f"/api/v1/analyses/{asked.json['data']['id']}/reproduce", headers=hr)
    assert reproduced.status_code == 200 and reproduced.json["data"]["exact"] is True
    assert client.get("/api/v1/benchmark", headers=hr).json["n_historical"] == 40
    assert client.get("/api/v1/hotspots", headers=hr).json["label"] == "Descriptive — not a prediction."
    assert client.get("/api/v1/methodology", headers=hr).json["full"] is True
    employee = _token(client, "employee", "Emp@12345")
    assert client.get("/api/v1/methodology", headers=employee).json["full"] is False
    assert client.get("/api/v1/questions", headers=employee).status_code == 403
    assert client.post("/api/v1/questions/q99", headers=hr, json={}).status_code == 400
