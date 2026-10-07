"""StatisticalAnalysis checked against hand-computed values and direct SciPy calls."""
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy import stats

from analysis.statistical_analysis import StatisticalAnalysis, effect_size_label
from analysis.variables import get
from utils.dataset_validation import read_csv, to_records

DATA = Path(__file__).resolve().parent / "data"


@pytest.fixture(scope="module")
def sample():
    """valid_sample.csv as the analysis DataFrame (0/1 binaries), 40 rows."""
    df, _ = read_csv(DATA / "valid_sample.csv")
    frame = pd.DataFrame(to_records(df))
    for column in ("attrition", "overtime"):
        frame[column] = frame[column].astype(int)
    return frame


@pytest.fixture()
def sa():
    return StatisticalAnalysis(alpha=0.05, correction_method="benjamini_hochberg", min_group_size=5)


# ------------------------------------------------------------- descriptive
def test_descriptives_match_hand_computed_values(sa, sample):
    # JobSatisfaction = 1,2,3,4 for ten rows each.
    d = sa.generate_descriptive_statistics(sample["job_satisfaction"], get("job_satisfaction"))
    assert (d["n"], d["missing"], d["mean"], d["median"], d["min"], d["max"]) == (40, 0, 2.5, 2.5, 1, 4)
    # SD = sqrt( 10·(1.5² + 0.5² + 0.5² + 1.5²) / 39 ) = sqrt(50/39)
    assert d["sd"] == pytest.approx(math.sqrt(50 / 39))
    assert [(f["value"], f["count"], f["percent"]) for f in d["frequencies"]] == [
        (1, 10, 25.0), (2, 10, 25.0), (3, 10, 25.0), (4, 10, 25.0)]
    assert d["frequencies"][3]["label"] == "4 (Very High)"


def test_descriptives_count_missing():
    series = pd.Series([1, 2, None, 4, None])
    d = StatisticalAnalysis().generate_descriptive_statistics(series, get("job_satisfaction"))
    assert (d["n"], d["missing"]) == (3, 2)
    assert d["mean"] == pytest.approx(7 / 3)


def test_binary_frequencies(sa, sample):
    d = sa.generate_descriptive_statistics(sample["attrition"], get("attrition"))
    assert [(f["label"], f["count"]) for f in d["frequencies"]] == [("Stayed", 30), ("Left", 10)]


# ------------------------------------------------------------ test choice
@pytest.mark.parametrize("x, y, expected", [
    ("job_satisfaction", "performance_rating", "spearman"),       # ordinal × ordinal
    ("job_satisfaction", "years_at_company", "spearman"),         # ordinal × continuous
    ("age", "monthly_income", "pearson"),                          # continuous × continuous
    ("job_satisfaction", "attrition", "mann_whitney"),            # ordinal × binary
    ("years_at_company", "attrition", "mann_whitney"),            # continuous × binary
    ("overtime", "attrition", "chi_square"),                      # binary × binary
    ("department_name", "attrition", "chi_square"),               # nominal × binary
    ("department_name", "marital_status", "chi_square"),          # nominal × nominal
])
def test_select_test_per_variable_pair(sa, x, y, expected):
    choice = sa.select_test(get(x), get(y))
    assert choice["test"] == expected
    assert choice["reason"]  # every result carries a one-sentence reason


def test_effect_size_labels():
    assert [effect_size_label(v) for v in (0.05, -0.1, 0.29, 0.3, -0.49, 0.5, 0.9)] == [
        "negligible", "small", "small", "medium", "medium", "large", "large"]


# ------------------------------------------------------------- the tests
def test_spearman_matches_scipy(sa, sample):
    result = sa.test_significance(sample, get("environment_satisfaction"), get("job_involvement"))
    rho, p = stats.spearmanr(sample["environment_satisfaction"], sample["job_involvement"])
    assert result["test"] == "spearman"
    assert result["statistic"] == pytest.approx(rho) and result["p_value"] == pytest.approx(p)
    assert result["effect_size"] == pytest.approx(rho)


def test_mann_whitney_matches_scipy_and_rank_biserial(sa, sample):
    result = sa.test_significance(sample, get("monthly_income"), get("attrition"))
    left = sample.loc[sample["attrition"] == 1, "monthly_income"].astype(float)
    stayed = sample.loc[sample["attrition"] == 0, "monthly_income"].astype(float)
    u, p = stats.mannwhitneyu(left, stayed, alternative="two-sided")
    assert result["test"] == "mann_whitney"
    assert result["statistic"] == pytest.approx(u) and result["p_value"] == pytest.approx(p)
    assert result["effect_size"] == pytest.approx(2 * u / (len(left) * len(stayed)) - 1)
    assert [g["n"] for g in result["groups"]] == [10, 30]
    # Continuous × binary also reports Welch's t as a secondary reference.
    t, tp = stats.ttest_ind(left, stayed, equal_var=False)
    assert result["secondary"]["statistic"] == pytest.approx(t) and result["secondary"]["p_value"] == pytest.approx(tp)


def test_chi_square_2x2_with_yates_and_phi(sa):
    # 2×2 table with every expected count >= 5: overtime yes/no × left/stayed = 20/10 and 15/55.
    df = pd.DataFrame({"overtime": [1] * 30 + [0] * 70,
                       "attrition": [1] * 20 + [0] * 10 + [1] * 15 + [0] * 55})
    result = sa.test_significance(df, get("overtime"), get("attrition"))
    table = pd.crosstab(df["overtime"], df["attrition"])
    chi2_yates, p, _, _ = stats.chi2_contingency(table, correction=True)
    chi2_plain = stats.chi2_contingency(table, correction=False)[0]
    assert result["test"] == "chi_square" and result["statistic_name"] == "χ² (Yates)"
    assert result["statistic"] == pytest.approx(chi2_yates) and result["p_value"] == pytest.approx(p)
    assert abs(result["effect_size"]) == pytest.approx(math.sqrt(chi2_plain / len(df)))
    assert result["direction"] == "positive"  # overtime "Yes" goes with "Left"


def test_fixture_overtime_attrition_uses_fisher(sa, sample):
    # In valid_sample the expected count for (overtime Yes, left) is 14·10/40 = 3.5 < 5.
    assert sa.test_significance(sample, get("overtime"), get("attrition"))["test"] == "fisher_exact"


def test_chi_square_cramers_v(sa, sample):
    result = sa.test_significance(sample, get("department_name"), get("attrition"))
    table = pd.crosstab(sample["department_name"], sample["attrition"])
    chi2, p, dof, _ = stats.chi2_contingency(table, correction=False)
    assert result["statistic"] == pytest.approx(chi2) and result["p_value"] == pytest.approx(p)
    assert result["degrees_of_freedom"] == dof == 2
    assert result["effect_size"] == pytest.approx(math.sqrt(chi2 / (40 * 1)))
    assert result["effect_size_name"] == "Cramér's V"


def test_fisher_exact_when_expected_counts_small():
    sa = StatisticalAnalysis(min_group_size=2)
    df = pd.DataFrame({"overtime": [1, 1, 1, 0, 0, 0, 0, 0, 0, 0],
                       "attrition": [1, 1, 0, 0, 0, 0, 0, 0, 1, 0]})
    result = sa.test_significance(df, get("overtime"), get("attrition"))
    assert result["test"] == "fisher_exact"
    assert result["p_value"] == pytest.approx(stats.fisher_exact(pd.crosstab(df["overtime"], df["attrition"]))[1])


def test_small_groups_are_insufficient_data():
    sa = StatisticalAnalysis(min_group_size=5)
    df = pd.DataFrame({"job_satisfaction": [1, 2, 3, 4, 2, 3, 4, 1], "attrition": [1, 1, 0, 0, 0, 0, 0, 0]})
    result = sa.test_significance(df, get("job_satisfaction"), get("attrition"))
    assert result["status"] == "insufficient_data" and "insufficient data" in result["message"]
    assert result["p_value"] is None


def test_no_variation_is_insufficient_data(sa):
    df = pd.DataFrame({"job_satisfaction": [2] * 10, "performance_rating": [3, 4] * 5})
    assert sa.test_significance(df, get("job_satisfaction"), get("performance_rating"))["status"] == "insufficient_data"


# -------------------------------------------------------------- correction
def test_benjamini_hochberg_known_example(sa):
    # Sorted p: 0.005 (rank 1), 0.01 (2), 0.03 (3), 0.04 (4); m = 4
    # raw p·m/rank: 0.02, 0.02, 0.04, 0.04 -> running minimum from the top keeps them.
    assert sa.apply_correction([0.01, 0.04, 0.03, 0.005]) == pytest.approx([0.02, 0.04, 0.04, 0.02])
    # Step-up case: rank 1 alone would be 0.01·3/1 = 0.03, but rank 2 gives 0.011·3/2 = 0.0165,
    # and adjusted values may not decrease with rank, so rank 1 becomes 0.0165 too.
    assert sa.apply_correction([0.01, 0.011, 0.04]) == pytest.approx([0.0165, 0.0165, 0.04])


def test_benjamini_hochberg_matches_scipy(sa):
    rng = np.random.default_rng(7)
    p_values = rng.uniform(0, 0.2, 25).tolist()
    assert sa.apply_correction(p_values) == pytest.approx(stats.false_discovery_control(p_values, method="bh").tolist())


def test_bonferroni_and_none_passthrough(sa):
    assert sa.apply_correction([0.01, None, 0.3], "bonferroni") == pytest.approx([0.02, None, 0.6])


def test_family_correction_decides_significance_on_adjusted_p():
    sa = StatisticalAnalysis(alpha=0.05)
    results = [{"status": "ok", "p_value": p, "effect_size": 0.2, "effect_label": "small", "direction": "positive"}
               for p in (0.04, 0.045, 0.001)]
    sa.apply_family_correction(results)
    # Raw 0.04 and 0.045 are < 0.05 but adjusted (BH, m = 3) are 0.045 -> still significant;
    assert [r["significant"] for r in results] == [True, True, True]
    results = [{"status": "ok", "p_value": p, "effect_size": 0.2, "effect_label": "small", "direction": None}
               for p in (0.04, 0.2, 0.3)]
    sa.apply_family_correction(results)
    assert results[0]["adjusted_p"] == pytest.approx(0.12) and results[0]["significant"] is False


# ---------------------------------------------------------------- alpha
def test_cronbach_alpha_known_example():
    # Item variances 1.3 + 0.7 + 1.0 = 3.0; total-score variance 8.2; k = 3
    # alpha = 3/2 · (1 − 3.0/8.2) = 0.95122
    items = pd.DataFrame({"a": [2, 3, 3, 4, 5], "b": [3, 3, 4, 4, 5], "c": [2, 2, 3, 4, 4]})
    result = StatisticalAnalysis().cronbach_alpha(items)
    assert result["alpha"] == pytest.approx(0.95122, abs=1e-4)
    assert result["n"] == 5 and result["items"] == 3 and result["acceptable"] is True


def test_cronbach_alpha_uses_complete_cases_only():
    items = pd.DataFrame({"a": [2, 3, 3, 4, 5, 1], "b": [3, 3, 4, 4, 5, None], "c": [2, 2, 3, 4, 4, 4]})
    assert StatisticalAnalysis().cronbach_alpha(items)["n"] == 5


def test_correlation_matrix_symmetry_and_diagonal(sa, sample):
    variables = [get("job_satisfaction"), get("environment_satisfaction"), get("years_at_company")]
    m = sa.generate_correlation_matrix(sample, variables)
    assert m["rho"][0][0] == 1.0 and m["rho"][0][1] == m["rho"][1][0]
    rho, p = stats.spearmanr(sample["job_satisfaction"], sample["years_at_company"])
    assert m["rho"][0][2] == pytest.approx(rho) and m["p"][2][0] == pytest.approx(p)
