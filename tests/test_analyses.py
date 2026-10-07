"""Analysis classes, insight wording and the AnalysisController (Phase 4)."""
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from analysis import ANALYSIS_CLASSES, AttritionAnalysis, PerformanceAnalysis, WellBeingAnalysis
from analysis.filters import apply_filters
from analysis.insights import CAUSATION_NOTE, FORBIDDEN_PATTERNS, check_language, describe_test_result
from analysis.statistical_analysis import StatisticalAnalysis
from analysis.variables import get
from app_core.extensions import db
from controllers.analysis_controller import AnalysisController
from models import AnalysisResult, EmployeeDataset, EmployeeRecord, User
from seed import seed_demo_data
from utils.dataset_validation import read_csv, to_records

DATA = Path(__file__).resolve().parent / "data"
IBM = Path(__file__).resolve().parent.parent / "sample_data" / "WA_Fn-UseC_-HR-Employee-Attrition.csv"
FORBIDDEN = re.compile("|".join(FORBIDDEN_PATTERNS), re.IGNORECASE)


def _frame(path):
    df, _ = read_csv(path)
    frame = pd.DataFrame(to_records(df))
    for column in ("attrition", "overtime"):
        frame[column] = frame[column].astype(int)
    return frame


@pytest.fixture(scope="module")
def sample():
    return _frame(DATA / "valid_sample.csv")


# --------------------------------------------------------------- analyses
@pytest.mark.parametrize("analysis_type", list(ANALYSIS_CLASSES))
def test_every_analysis_returns_plain_json_with_note_last(sample, analysis_type):
    result = ANALYSIS_CLASSES[analysis_type]().run(sample, {})
    json.dumps(result)  # plain data only: must serialise
    assert result["n"] == 40 and result["analysis_type"] == analysis_type
    assert result["insights"][-1] == CAUSATION_NOTE


def test_attrition_rate(sample):
    metrics = AttritionAnalysis().run(sample, {})["metrics"]["attrition"]
    assert metrics == {"n": 40, "left": 10, "stayed": 30, "rate": 25.0}


def test_attrition_rate_by_level(sample):
    # JobSatisfaction level 1 = rows 0..9, of which i % 4 == 0 -> 0, 4, 8 -> 3 left of 10.
    result = AttritionAnalysis().run(sample, {})
    js = next(r for r in result["metrics"]["rates_by_level"] if r["variable"] == "job_satisfaction")
    assert js["levels"][0] == {"value": 1, "label": "1 (Low)", "n": 10, "left": 3, "rate": 30.0, "hidden": False}


def test_wellbeing_metrics_and_wbi(sample):
    result = WellBeingAnalysis().run(sample, {})
    js = next(i for i in result["metrics"]["items"] if i["variable"] == "job_satisfaction")
    assert js["mean"] == 2.5
    assert result["metrics"]["overtime"] == {"n": 40, "yes": 14, "percent_yes": 35.0}
    # WBI = row mean of the five items; check against a direct pandas calculation.
    items = ["environment_satisfaction", "job_satisfaction", "relationship_satisfaction", "work_life_balance",
             "job_involvement"]
    assert result["metrics"]["wbi"]["mean"] == pytest.approx(sample[items].mean(axis=1).mean())
    assert result["metrics"]["cronbach_alpha"]["items"] == 5


def test_low_alpha_produces_note(sample):
    result = WellBeingAnalysis().run(sample, {})
    alpha = result["metrics"]["cronbach_alpha"]["alpha"]
    assert alpha < 0.7
    assert any("not internally consistent" in note for note in result["notes"])


def test_performance_two_values_uses_mann_whitney_and_spearman(sample):
    result = PerformanceAnalysis().run(sample, {})
    assert result["metrics"]["distinct_ratings"] == [3, 4]
    tests = {t["test"] for t in result["tests"]}
    assert {"mann_whitney", "spearman"} <= tests
    assert any("only two distinct values" in note for note in result["notes"])
    assert result["metrics"]["validation_check"]["x"] == "percent_salary_hike"


def test_min_sample_size_gives_descriptives_only(sample):
    result = AttritionAnalysis().run(sample, {"min_sample_size": 50})
    assert result["tests"] == [] and result["inferential"] is False
    assert "Inferential tests not performed: sample size (n = 40) is below the configured minimum of 50." \
        in result["notes"]
    assert result["metrics"]["attrition"]["rate"] == 25.0  # descriptives still shown


def test_correction_family_covers_all_tests(sample):
    result = AttritionAnalysis().run(sample, {})
    ok = [t for t in result["tests"] if t["status"] == "ok"]
    assert ok and all(t["adjusted_p"] is not None and t["adjusted_p"] >= t["p_value"] for t in ok)


def test_department_comparison_hides_small_survey_groups(sample):
    small = sample.head(12)
    result = ANALYSIS_CLASSES["department"]().run(small, {"data_source": "survey", "min_sample_size": 10})
    assert all(r["hidden"] for r in result["metrics"]["departments"])  # 4 per department < 5
    assert any("insufficient responses" in n for n in result["notes"])


def test_empty_data_is_handled():
    result = AttritionAnalysis().run(pd.DataFrame(columns=["attrition", "job_satisfaction"]), {})
    assert result["n"] == 0 and result["insights"][-1] == CAUSATION_NOTE


# ---------------------------------------------------------------- insights
def test_check_language_rejects_causal_words():
    for sentence in ("Overtime causes attrition.", "Low pay leads to exits.", "Satisfaction drives retention.",
                     "The impact of overtime", "The effect of training on performance"):
        with pytest.raises(ValueError):
            check_language(sentence)
    assert check_language("Overtime showed an association with attrition (effect size small).")


@pytest.mark.parametrize("analysis_type", list(ANALYSIS_CLASSES))
def test_generated_insights_never_contain_causal_words(sample, analysis_type):
    frames = [sample] + ([_frame(IBM)] if IBM.exists() else [])
    for frame in frames:
        for sentence in ANALYSIS_CLASSES[analysis_type]().run(frame, {})["insights"]:
            assert not FORBIDDEN.search(sentence), sentence


def test_non_significant_result_still_produces_an_insight():
    sa = StatisticalAnalysis()
    df = pd.DataFrame({"job_satisfaction": [1, 2, 3, 4] * 10, "attrition": [0, 1, 1, 0, 0] * 8})
    result = sa.apply_family_correction([sa.test_significance(df, get("job_satisfaction"), get("attrition"))])[0]
    assert result["significant"] is False
    sentence = describe_test_result(result)
    assert sentence.startswith("No statistically significant association was found between Job Satisfaction "
                               "and Attrition")
    assert "adjusted p = " in sentence and "n = 40" in sentence


def test_significant_negligible_effect_is_flagged():
    result = {"status": "ok", "x_label": "A", "y_label": "B", "statistic_name": "ρ", "statistic": 0.05,
              "test_label": "Spearman rank correlation", "n": 5000, "significant": True, "effect_label": "negligible",
              "direction": "positive", "adjusted_p": 0.001}
    assert describe_test_result(result).endswith("although the effect size is negligible.")


# ----------------------------------------------------------------- filters
def test_filters(sample):
    filtered, notes = apply_filters(sample, {"department": "Sales", "overtime": "yes", "age_band": "30-39"})
    assert notes == []
    assert set(filtered["department_name"]) == {"Sales"} and set(filtered["overtime"]) == {1}
    assert filtered["age"].between(30, 39).all()


def test_filter_missing_from_source_is_reported():
    df = pd.DataFrame({"job_satisfaction": [1, 2], "department_name": ["A", "B"]})
    filtered, notes = apply_filters(df, {"gender": "Female"})
    assert len(filtered) == 2 and "not available" in notes[0]


# -------------------------------------------------------------- controller
def _store_sample_dataset(app, active=True):
    with app.app_context():
        hr = db.session.scalar(db.select(User).filter_by(username="hr"))
        df, _ = read_csv(DATA / "valid_sample.csv")
        dataset = EmployeeDataset(name="sample", original_filename="valid_sample.csv", stored_path="x",
                                  uploaded_by=hr.id, status="cleaned", is_active=active, raw_row_count=40,
                                  clean_row_count=40, cleaning_log={"rows_before": 40, "rows_after": 40, "steps": []})
        db.session.add(dataset)
        db.session.flush()
        db.session.add_all(EmployeeRecord(dataset_id=dataset.id, **r) for r in to_records(df))
        db.session.commit()
        return dataset.id, hr.id


def test_controller_historical_run_is_saved(app):
    dataset_id, hr_id = _store_sample_dataset(app)
    with app.app_context():
        result = AnalysisController().start_analysis("attrition", "historical", {}, hr_id)
        assert result.success
        saved = db.session.get(AnalysisResult, result.data["id"])
        assert saved.data_source == "historical" and saved.dataset_id == dataset_id
        assert saved.sample_size == 40 and saved.results["metrics"]["attrition"]["rate"] == 25.0
        assert saved.parameters["alpha"] == 0.05 and saved.parameters["correction_method"] == "benjamini_hochberg"
        assert saved.insights[-1] == CAUSATION_NOTE


def test_controller_uses_settings_and_filters(app):
    _, hr_id = _store_sample_dataset(app)
    with app.app_context():
        from models import SystemSetting
        db.session.get(SystemSetting, "correction_method").value = "bonferroni"
        db.session.commit()
        result = AnalysisController().start_analysis("attrition", "historical", {"department": "Sales"}, hr_id)
        assert result.data["parameters"]["correction_method"] == "bonferroni"
        assert result.data["parameters"]["filters"] == {"department": "Sales"}
        assert result.data["sample_size"] == 14  # i % 3 == 0 for i in 0..39


def test_controller_without_active_dataset(app):
    _store_sample_dataset(app, active=False)
    with app.app_context():
        result = AnalysisController().start_analysis("attrition", "historical", {}, 1)
        assert not result.success and "No active dataset" in result.message


def test_controller_survey_source_never_mixes_with_historical(app):
    _, hr_id = _store_sample_dataset(app)
    with app.app_context():
        seed_demo_data()
        df, meta = AnalysisController().prepare_analysis_data("survey")
        assert meta["source"] == "survey" and meta["dataset_id"] is None
        assert len(df) == 15  # the demo employees' current-period surveys only, not the 40 IBM rows
        assert "age" not in df.columns
        result = AnalysisController().start_analysis("wellbeing", "survey", {}, hr_id)
        assert result.data["data_source"] == "survey" and result.data["sample_size"] == 15
        assert any("below the configured minimum" in n for n in result.data["results"]["notes"])


def test_years_at_company_for_survey_rows(app):
    with app.app_context():
        seed_demo_data()
        df, _ = AnalysisController().prepare_analysis_data("survey")
        assert (df["years_at_company"] >= 0).all()
        assert df["years_at_company"].max() <= date.today().year - 2016 + 1
