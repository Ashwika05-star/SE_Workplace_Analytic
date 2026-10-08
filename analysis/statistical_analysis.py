"""StatisticalAnalysis — descriptive statistics, test selection, significance testing,
multiple-comparison correction, effect sizes and Cronbach's alpha (CLAUDE.md Section 9).

Pure pandas/NumPy/SciPy: no Flask, no database. Every public method returns plain Python
data (dicts, lists, floats, None) so results can be saved as JSON and served by an API.
"""
from __future__ import annotations

import math
from typing import Optional

import numpy as np
import pandas as pd
from scipy import stats

from .variables import BINARY, CONTINUOUS, NOMINAL, ORDINAL, Variable

TEST_LABELS = {
    "spearman": "Spearman rank correlation",
    "pearson": "Pearson correlation",
    "mann_whitney": "Mann-Whitney U test (two-sided)",
    "chi_square": "Chi-square test of independence",
    "fisher_exact": "Fisher's exact test",
}
EFFECT_NAMES = {
    "spearman": "ρ (rho)",
    "pearson": "r",
    "mann_whitney": "rank-biserial r",
    "chi_square_2x2": "φ (phi)",
    "fisher_exact": "φ (phi)",
    "chi_square": "Cramér's V",
}


def _plain(value):
    """NumPy scalars -> Python numbers; NaN/inf -> None (JSON has no NaN)."""
    if value is None:
        return None
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating, float)):
        value = float(value)
        return None if math.isnan(value) or math.isinf(value) else value
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def effect_size_label(value: Optional[float]) -> Optional[str]:
    """Section 9.5 thresholds on the absolute value."""
    if value is None:
        return None
    size = abs(value)
    if size < 0.1:
        return "negligible"
    if size < 0.3:
        return "small"
    if size < 0.5:
        return "medium"
    return "large"


class StatisticalAnalysis:
    def __init__(self, alpha: float = 0.05, correction_method: str = "benjamini_hochberg",
                 min_group_size: int = 5):
        self.alpha = float(alpha)
        self.correction_method = correction_method
        self.min_group_size = int(min_group_size)

    # ------------------------------------------------------------ descriptive
    def generate_descriptive_statistics(self, series: pd.Series, variable: Variable) -> dict:
        """Section 9.1: n, missing, mean, median, SD, min, max for numeric/ordinal;
        frequency + percentage for categorical and ordinal."""
        total = int(len(series))
        clean = series.dropna()
        result = {"variable": variable.name, "label": variable.label, "level": variable.level,
                  "n": int(len(clean)), "missing": total - int(len(clean))}
        if variable.level in (ORDINAL, CONTINUOUS) and len(clean):
            values = clean.astype(float)
            result.update({
                "mean": _plain(values.mean()),
                "median": _plain(values.median()),
                "sd": _plain(values.std(ddof=1)) if len(values) > 1 else None,
                "min": _plain(values.min()),
                "max": _plain(values.max()),
            })
        if variable.level in (ORDINAL, BINARY, NOMINAL) and len(clean):
            counts = clean.value_counts()
            keys = sorted(counts.index, key=lambda k: (str(type(k)), k))
            if variable.level == ORDINAL and variable.valid_range and variable.valid_range[1] is not None:
                low, high = variable.valid_range
                keys = list(range(int(low), int(high) + 1))
            result["frequencies"] = [
                {"value": _plain(k), "label": variable.value_label(k), "count": int(counts.get(k, 0)),
                 "percent": _plain(round(100 * counts.get(k, 0) / len(clean), 1))}
                for k in keys
            ]
        return result

    def generate_correlation_matrix(self, df: pd.DataFrame, variables: list) -> dict:
        """Spearman ρ for every pair (pairwise complete cases) with raw p-values.
        Correction across the unique pairs is applied by the caller's family."""
        names = [v.name for v in variables]
        size = len(names)
        rho = [[None] * size for _ in range(size)]
        p = [[None] * size for _ in range(size)]
        n = [[None] * size for _ in range(size)]
        for i in range(size):
            for j in range(size):
                pair = df[[names[i], names[j]]].dropna() if i != j else df[[names[i]]].dropna()
                n[i][j] = int(len(pair))
                if i == j:
                    rho[i][j], p[i][j] = 1.0, 0.0
                elif j > i and len(pair) >= 3 and pair.iloc[:, 0].nunique() > 1 and pair.iloc[:, 1].nunique() > 1:
                    r, pv = stats.spearmanr(pair.iloc[:, 0], pair.iloc[:, 1])
                    rho[i][j] = rho[j][i] = _plain(r)
                    p[i][j] = p[j][i] = _plain(pv)
        return {"variables": names, "labels": [v.label for v in variables], "rho": rho, "p": p, "n": n,
                "method": "spearman"}

    # ---------------------------------------------------------- test choice
    def select_test(self, x: Variable, y: Variable) -> dict:
        """Choose the test from the two variables' measurement levels (Section 9.3)."""
        levels = {x.level, y.level}
        if x.level == BINARY and y.level == BINARY:
            return {"test": "chi_square", "effect_size": "phi",
                    "reason": "Both variables are binary (two groups each), so a chi-square test on the 2×2 table "
                              "is used (Fisher's exact test if any expected count is below 5)."}
        if NOMINAL in levels and levels <= {NOMINAL, BINARY}:
            return {"test": "chi_square", "effect_size": "cramers_v",
                    "reason": "At least one variable is nominal (unordered categories), so a chi-square test of "
                              "independence is used."}
        if BINARY in levels and levels & {ORDINAL, CONTINUOUS}:
            return {"test": "mann_whitney", "effect_size": "rank_biserial",
                    "reason": "One variable splits employees into two groups and the other is ordered or numeric; "
                              "the Mann-Whitney U test compares the two groups without assuming a normal distribution."}
        if x.level == CONTINUOUS and y.level == CONTINUOUS:
            return {"test": "pearson", "effect_size": "r",
                    "reason": "Both variables are continuous, so Pearson's correlation is used."}
        if levels <= {ORDINAL, CONTINUOUS}:
            return {"test": "spearman", "effect_size": "rho",
                    "reason": "At least one variable is an ordered rating scale, so Spearman's rank correlation is "
                              "used (it needs only the order of the values, not equal spacing)."}
        raise ValueError(f"No test defined for {x.level} × {y.level}")

    # ------------------------------------------------------------ the tests
    def test_significance(self, df: pd.DataFrame, x: Variable, y: Variable, test: Optional[str] = None,
                          reason: Optional[str] = None) -> dict:
        """Run the selected test on complete cases of x and y. Returns a plain dict with the
        statistic, raw p-value, effect size and its label. `adjusted_p` and `significant`
        are filled in later by apply_family_correction (one family per analysis run)."""
        choice = self.select_test(x, y)
        test = test or choice["test"]
        reason = reason or (choice["reason"] if test == choice["test"] else self._reason_for(test))
        data = df[[x.name, y.name]].dropna()
        base = {"x": x.name, "x_label": x.label, "y": y.name, "y_label": y.label, "test": test,
                "test_label": TEST_LABELS[test], "reason": reason, "n": int(len(data)), "status": "ok",
                "message": None, "statistic_name": None, "statistic": None, "p_value": None,
                "effect_size_name": None, "effect_size": None, "effect_label": None, "direction": None,
                "adjusted_p": None, "significant": None, "groups": [], "secondary": None, "warnings": [],
                "purpose": "primary"}  # primary | ordered_trend | any_level_difference | supplementary
        if test in ("spearman", "pearson"):
            return self._correlation(data, x, y, test, base)
        if test == "mann_whitney":
            return self._mann_whitney(data, x, y, base)
        return self._chi_square(data, x, y, base)

    @staticmethod
    def _reason_for(test: str) -> str:
        return {
            "spearman": "Spearman's rank correlation is also reported because the outcome is an ordered scale.",
            "mann_whitney": "Mann-Whitney U compares the two groups without assuming a normal distribution.",
            "pearson": "Pearson's correlation measures a straight-line relationship between two numeric variables.",
            "chi_square": "A chi-square test compares observed and expected counts in the cross-table.",
        }[test]

    def _insufficient(self, base: dict, message: str) -> dict:
        base.update({"status": "insufficient_data", "message": message})
        return base

    def _correlation(self, data, x, y, test, base):
        if len(data) < 3:
            return self._insufficient(base, f"insufficient data (n = {len(data)}; at least 3 needed)")
        for var in (x, y):
            if data[var.name].nunique() < 2:
                return self._insufficient(base, f"insufficient data ({var.label} has no variation)")
        a, b = data[x.name].astype(float), data[y.name].astype(float)
        r, p = stats.spearmanr(a, b) if test == "spearman" else stats.pearsonr(a, b)
        r, p = _plain(r), _plain(p)
        base.update({"statistic_name": "ρ" if test == "spearman" else "r", "statistic": r, "p_value": p,
                     "effect_size_name": EFFECT_NAMES[test], "effect_size": r, "effect_label": effect_size_label(r),
                     "direction": None if r is None or r == 0 else ("positive" if r > 0 else "negative")})
        return base

    def _mann_whitney(self, data, x, y, base):
        """The binary variable defines the two groups; the other variable is compared.
        Rank-biserial r = 2·U1/(n1·n0) − 1, where group 1 is the 'Yes'/'Left'/coded-1 group:
        positive r means higher values in group 1."""
        group_var, value_var = (x, y) if x.level == BINARY else (y, x)
        values = data[value_var.name].astype(float)
        codes = data[group_var.name].astype(int)
        g1, g0 = values[codes == 1], values[codes == 0]
        base["groups"] = [
            {"group": group_var.value_label(code), "code": code, "n": int(len(g)),
             "mean": _plain(g.mean()) if len(g) else None, "median": _plain(g.median()) if len(g) else None,
             "sd": _plain(g.std(ddof=1)) if len(g) > 1 else None}
            for code, g in ((1, g1), (0, g0))
        ]
        base["group_variable"], base["value_variable"] = group_var.name, value_var.name
        if min(len(g1), len(g0)) < self.min_group_size:
            return self._insufficient(base, f"insufficient data (each group needs at least {self.min_group_size}; "
                                            f"groups have {len(g1)} and {len(g0)})")
        if values.nunique() < 2:
            return self._insufficient(base, f"insufficient data ({value_var.label} has no variation)")
        u1, p = stats.mannwhitneyu(g1, g0, alternative="two-sided")
        r = 2 * float(u1) / (len(g1) * len(g0)) - 1
        base.update({"statistic_name": "U", "statistic": _plain(u1), "p_value": _plain(p),
                     "effect_size_name": EFFECT_NAMES["mann_whitney"], "effect_size": _plain(r),
                     "effect_label": effect_size_label(r),
                     "direction": None if r == 0 else ("positive" if r > 0 else "negative")})
        if value_var.level == CONTINUOUS and (g1.nunique() < 2 or g0.nunique() < 2):
            base["secondary"] = {"test": "welch_t", "test_label": "Welch's t-test (secondary reference only)",
                                 "statistic_name": "t", "statistic": None, "p_value": None,
                                 "note": "Not computed: a group has no spread, so the t-test would be unreliable."}
        elif value_var.level == CONTINUOUS:
            t, tp = stats.ttest_ind(g1, g0, equal_var=False)
            base["secondary"] = {"test": "welch_t", "test_label": "Welch's t-test (secondary reference only)",
                                 "statistic_name": "t", "statistic": _plain(t), "p_value": _plain(tp),
                                 "note": "Shown for reference; significance is decided by the Mann-Whitney test."}
        return base

    def _chi_square(self, data, x, y, base):
        table = pd.crosstab(data[x.name], data[y.name])
        base["table"] = {"rows": [x.value_label(i) for i in table.index],
                         "columns": [y.value_label(c) for c in table.columns],
                         "counts": table.values.astype(int).tolist()}
        if table.shape[0] < 2 or table.shape[1] < 2:
            return self._insufficient(base, "insufficient data (a variable has only one category)")
        small = [*table.sum(axis=1).tolist(), *table.sum(axis=0).tolist()]
        if min(small) < self.min_group_size:
            return self._insufficient(base, f"insufficient data (every group needs at least {self.min_group_size})")
        n = int(table.values.sum())
        chi2_raw, _, _, expected = stats.chi2_contingency(table, correction=False)
        is_2x2 = table.shape == (2, 2)
        if is_2x2:
            (a, b), (c, d) = table.values.astype(float)  # rows: x=0,1 ; cols: y=0,1
            denominator = math.sqrt((a + b) * (c + d) * (a + c) * (b + d))
            phi = (d * a - b * c) / denominator if denominator else 0.0  # positive: x=1 goes with y=1
            if (expected < 5).any():
                _, p = stats.fisher_exact(table.values)
                base.update({"test": "fisher_exact", "test_label": TEST_LABELS["fisher_exact"],
                             "reason": "Both variables are binary and at least one expected count is below 5, so "
                                       "Fisher's exact test is used instead of chi-square.",
                             "statistic_name": "χ²", "statistic": _plain(chi2_raw)})
            else:
                chi2, p, _, _ = stats.chi2_contingency(table, correction=True)  # Yates for 2×2
                base.update({"statistic_name": "χ² (Yates)", "statistic": _plain(chi2)})
            base.update({"p_value": _plain(p), "effect_size_name": EFFECT_NAMES["chi_square_2x2"],
                         "effect_size": _plain(phi), "effect_label": effect_size_label(phi),
                         "direction": None if phi == 0 else ("positive" if phi > 0 else "negative")})
        else:
            _, p, dof, _ = stats.chi2_contingency(table, correction=False)
            v = math.sqrt(chi2_raw / (n * (min(table.shape) - 1)))
            base.update({"statistic_name": "χ²", "statistic": _plain(chi2_raw), "p_value": _plain(p),
                         "degrees_of_freedom": int(dof), "effect_size_name": EFFECT_NAMES["chi_square"],
                         "effect_size": _plain(v), "effect_label": effect_size_label(v)})
            low_share = float((expected < 5).mean())
            if low_share > 0.2:
                base["warnings"].append(f"{low_share:.0%} of expected counts are below 5 (more than 20%), so the "
                                        "chi-square approximation may be unreliable.")
        return base

    # ----------------------------------------------------------- correction
    def apply_correction(self, p_values: list, method: Optional[str] = None) -> list:
        """Adjust a family of p-values. None entries (tests not run) are passed through.

        Benjamini–Hochberg controls the false discovery rate: sort the m p-values,
        p_(i) * m / i, then take the running minimum from the largest down (so adjusted
        values never decrease), capped at 1. Bonferroni multiplies each p by m.
        """
        method = method or self.correction_method
        present = [(i, p) for i, p in enumerate(p_values) if p is not None]
        adjusted = [None] * len(p_values)
        m = len(present)
        if m == 0:
            return adjusted
        if method == "bonferroni":
            for i, p in present:
                adjusted[i] = min(1.0, p * m)
            return adjusted
        if method != "benjamini_hochberg":
            raise ValueError(f"Unknown correction method: {method}")
        ordered = sorted(present, key=lambda item: item[1])
        running = 1.0
        for rank in range(m, 0, -1):
            index, p = ordered[rank - 1]
            running = min(running, p * m / rank)
            adjusted[index] = min(1.0, running)
        return adjusted

    def apply_family_correction(self, results: list) -> list:
        """All tests of one analysis run form one family; significance uses adjusted p."""
        adjusted = self.apply_correction([r["p_value"] if r["status"] == "ok" else None for r in results])
        for result, adj in zip(results, adjusted):
            result["adjusted_p"] = _plain(adj)
            result["significant"] = None if adj is None else bool(adj < self.alpha)
            result["relationship"] = self.identify_relationship(result)
        return results

    def identify_relationship(self, result: dict) -> dict:
        """Summarise a tested pair as strength + direction + significance (for insights/ranking)."""
        return {"strength": result.get("effect_label"), "direction": result.get("direction"),
                "significant": result.get("significant"),
                "abs_effect": None if result.get("effect_size") is None else abs(result["effect_size"])}

    # ------------------------------------------------------- reliability
    def cronbach_alpha(self, items: pd.DataFrame) -> Optional[dict]:
        """α = k/(k−1) · (1 − Σ item variances / variance of the total score),
        on employees who answered every item (listwise)."""
        complete = items.dropna().astype(float)
        k = complete.shape[1]
        if k < 2 or len(complete) < 2:
            return None
        item_variances = complete.var(axis=0, ddof=1).sum()
        total_variance = complete.sum(axis=1).var(ddof=1)
        if total_variance == 0:
            return None
        alpha = (k / (k - 1)) * (1 - item_variances / total_variance)
        return {"alpha": _plain(round(float(alpha), 4)), "n": int(len(complete)), "items": k,
                "acceptable": bool(alpha >= 0.7)}
