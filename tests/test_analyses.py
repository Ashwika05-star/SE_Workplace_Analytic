"""Analysis classes, insight wording and the AnalysisController (Phase 4)."""
import json
import re
from datetime import date
from pathlib import Path

import pandas as pd
import pytest

from analysis import ANALYSIS_CLASSES, AttritionAnalysis, PerformanceAnalysis, WellBeingAnalysis
from analysis.filters import apply_filters
from analysis.insights import (
    CAUSATION_NOTE,
    FORBIDDEN_PATTERNS,
    check_language,
    describe_group_difference,
    describe_test_result,
)
from analysis.statistical_analysis import StatisticalAnalysis
from analysis.variables import get
from app_core.extensions import db
from controllers.analysis_controller import AnalysisController
from models import AnalysisResult
from seed import seed_demo_data
from tests.conftest import store_sample_dataset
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


def test_performance_two_values_spearman_is_supplementary_outside_family(sample):
    result = PerformanceAnalysis().run(sample, {})
    assert result["metrics"]["distinct_ratings"] == [3, 4]
    # Correction family: one test per predictor (Mann-Whitney, chi-square/Fisher for OverTime) — no Spearman.
    assert {t["test"] for t in result["tests"]} <= {"mann_whitney", "chi_square", "fisher_exact"}
    assert len(result["tests"]) == len(result["metrics"]["predictors"])
    supplementary = result["supplementary"]
    assert supplementary and all(t["test"] == "spearman" and t["purpose"] == "supplementary" for t in supplementary)
    assert all(t["adjusted_p"] is None and t["significant"] is None for t in supplementary)
    assert any("Supplementary statistic, not part of the correction family" in s for s in result["insights"])
    assert any("supplementary statistic outside the family" in note for note in result["notes"])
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


def test_significant_negligible_effect_wording_has_no_repetition():
    result = {"status": "ok", "x_label": "A", "y_label": "B", "statistic_name": "ρ", "statistic": 0.05,
              "test_label": "Spearman rank correlation", "n": 5000, "significant": True, "effect_label": "negligible",
              "effect_size_name": "ρ (rho)", "effect_size": 0.05, "direction": "positive", "adjusted_p": 0.001}
    sentence = describe_test_result(result)
    assert sentence.startswith("A showed a statistically significant but negligible association with B (")
    assert sentence.count("negligible") == 1


def test_mann_whitney_attrition_sentence_states_direction_and_effect_size():
    result = {"status": "ok", "test": "mann_whitney", "x": "job_satisfaction", "x_label": "Job Satisfaction",
              "y": "attrition", "y_label": "Attrition", "value_variable": "job_satisfaction", "significant": True,
              "effect_size": -0.156, "effect_label": "small", "adjusted_p": 0.0002, "n": 1470}
    assert describe_group_difference(result, "Employees who left", "those who stayed") == (
        "Employees who left reported lower Job Satisfaction than those who stayed (Mann-Whitney U, "
        "rank-biserial r = \u22120.16, small, adjusted p < 0.001, n = 1470).")
    context = dict(result, x="years_at_company", x_label="Years at Company", value_variable="years_at_company",
                   effect_size=0.3)
    assert describe_group_difference(context, "Employees who left", "those who stayed").startswith(
        "Employees who left had higher Years at Company than those who stayed")
    not_significant = dict(result, significant=False, statistic=1.0, statistic_name="U",
                           test_label="Mann-Whitney U test (two-sided)", adjusted_p=0.4)
    assert describe_group_difference(not_significant, "x", "y").startswith("No statistically significant association")


def test_attrition_items_get_mann_whitney_and_chi_square_in_one_family(sample):
    from scipy import stats as sp

    result = AttritionAnalysis().run(sample, {})
    items = ["environment_satisfaction", "job_satisfaction", "relationship_satisfaction", "work_life_balance",
             "job_involvement"]
    for item in items:
        pair = [t for t in result["tests"] if t["x"] == item]
        assert [t["purpose"] for t in pair] == ["ordered_trend", "any_level_difference"]
        assert pair[0]["test"] == "mann_whitney" and pair[1]["test"] == "chi_square"
        assert all(t["reason"].startswith("Mann-Whitney tests for an ordered trend; chi-square tests whether") for t in pair)
        chi = pair[1]
        table = pd.crosstab(sample[item], sample["attrition"])
        chi2, p, dof, expected = sp.chi2_contingency(table, correction=False)
        assert chi["statistic"] == pytest.approx(chi2) and chi["p_value"] == pytest.approx(p)
        assert chi["degrees_of_freedom"] == 3 and chi["effect_size_name"] == "Cramér's V"
        assert chi["effect_size"] == pytest.approx((chi2 / (40 * 1)) ** 0.5)
        # 10 employees per level, 25% left -> expected "left" count 2.5 < 5 in 4 of 8 cells -> warning.
        assert chi["warnings"] and "expected counts are below 5" in chi["warnings"][0]
    # One family: 5 items × 2 tests + OverTime + Years at Company + Distance from Home = 13 p-values.
    ok = [t for t in result["tests"] if t["status"] == "ok"]
    assert len(result["tests"]) == 13
    raw = [t["p_value"] for t in ok]
    expected_adjusted = StatisticalAnalysis().apply_correction(raw)
    assert [t["adjusted_p"] for t in ok] == pytest.approx(expected_adjusted)


def test_attrition_insights_show_rate_for_every_level(sample):
    result = AttritionAnalysis().run(sample, {})
    levels = sum(len(r["levels"]) for r in result["metrics"]["rates_by_level"])
    rate_sentences = [s for s in result["insights"] if "had an observed attrition rate of" in s]
    assert levels == 5 * 4 + 2 and len(rate_sentences) == levels
    assert any("Job Satisfaction = 2 (Medium)" in s for s in rate_sentences)  # not only lowest/highest


def test_rankings_separate_wellbeing_factors_from_context(sample):
    result = AttritionAnalysis().run(sample, {})
    rankings = result["rankings"]
    assert {r["factor"] for r in rankings["context"]} <= {"years_at_company", "distance_from_home"}
    assert {r["factor"] for r in rankings["wellbeing"]} <= {
        "environment_satisfaction", "job_satisfaction", "relationship_satisfaction", "work_life_balance",
        "job_involvement", "overtime"}
    # Each factor ranked once (the level-difference chi-square tests are not ranked).
    assert len({r["factor"] for r in rankings["wellbeing"]}) == len(rankings["wellbeing"])
    for group in rankings.values():
        assert [r["abs_effect"] for r in group] == sorted((r["abs_effect"] for r in group), reverse=True)
    assert any(s.startswith("Among the well-being factors") for s in result["insights"])
    assert any(s.startswith("Among the context variables") for s in result["insights"])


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
def test_controller_historical_run_is_saved(app):
    dataset_id, hr_id = store_sample_dataset(app)
    with app.app_context():
        result = AnalysisController().start_analysis("attrition", "historical", {}, hr_id)
        assert result.success
        saved = db.session.get(AnalysisResult, result.data["id"])
        assert saved.data_source == "historical" and saved.dataset_id == dataset_id
        assert saved.sample_size == 40 and saved.results["metrics"]["attrition"]["rate"] == 25.0
        assert saved.parameters["alpha"] == 0.05 and saved.parameters["correction_method"] == "benjamini_hochberg"
        assert saved.insights[-1] == CAUSATION_NOTE


def test_controller_uses_settings_and_filters(app):
    _, hr_id = store_sample_dataset(app)
    with app.app_context():
        from models import SystemSetting
        db.session.get(SystemSetting, "correction_method").value = "bonferroni"
        db.session.commit()
        result = AnalysisController().start_analysis("attrition", "historical", {"department": "Sales"}, hr_id)
        assert result.data["parameters"]["correction_method"] == "bonferroni"
        assert result.data["parameters"]["filters"] == {"department": "Sales"}
        assert result.data["sample_size"] == 14  # i % 3 == 0 for i in 0..39


def test_controller_without_active_dataset(app):
    store_sample_dataset(app, active=False)
    with app.app_context():
        result = AnalysisController().start_analysis("attrition", "historical", {}, 1)
        assert not result.success and "No active dataset" in result.message


def test_controller_survey_source_never_mixes_with_historical(app):
    _, hr_id = store_sample_dataset(app)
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
