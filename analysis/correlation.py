"""CorrelationAnalysis — Spearman matrix of the well-being items, PerformanceRating and numeric
context variables. Attrition is deliberately NOT in the matrix (binary; see AttritionAnalysis)."""
from __future__ import annotations

from .base import Analysis
from .insights import describe_test_result, fmt_num
from .variables import WELLBEING_ITEMS, get

MATRIX_VARIABLES = (*WELLBEING_ITEMS, "performance_rating", "years_at_company", "distance_from_home",
                    "training_times_last_year", "age", "monthly_income", "total_working_years", "job_level")


class CorrelationAnalysis(Analysis):
    analysis_type = "correlation"
    title = "Correlation analysis"

    def _variables(self) -> list:
        return [get(v) for v in MATRIX_VARIABLES if self.has(v) and self.df[v].nunique() > 1]

    def calculate_metrics(self) -> dict:
        variables = self._variables()
        return {"matrix": self.stats.generate_correlation_matrix(self.df, variables),
                "descriptives": [self.stats.generate_descriptive_statistics(self.df[v.name], v) for v in variables]}

    def analyze_relationships(self) -> list:
        variables = self._variables()
        results = []
        for i, x in enumerate(variables):
            for y in variables[i + 1:]:
                results.append(self.stats.test_significance(self.df, x, y, test="spearman"))
        return results

    def extra_notes(self, result: dict) -> list:
        notes = ["Attrition is not included in the matrix because it is binary; see the attrition analysis.",
                 "All pairs form one correction family; significance is decided on adjusted p."]
        matrix = result["metrics"]["matrix"]
        if result["tests"]:
            index = {name: i for i, name in enumerate(matrix["variables"])}
            matrix["p_adjusted"] = [[None] * len(index) for _ in index]
            for t in result["tests"]:
                i, j = index[t["x"]], index[t["y"]]
                matrix["p_adjusted"][i][j] = matrix["p_adjusted"][j][i] = t["adjusted_p"]
        return notes

    def build_charts(self, result: dict) -> list:
        matrix = result["metrics"]["matrix"]
        if len(matrix["variables"]) < 2:
            return []
        text = [[("—" if v is None else f"{v:.2f}") for v in row] for row in matrix["rho"]]
        return [self.chart("correlation-heatmap", "Spearman correlation matrix (ρ)", "heatmap",
                           {"x": matrix["labels"], "y": matrix["labels"], "z": matrix["rho"], "text": text,
                            "zmin": -1, "zmax": 1, "colorbar_title": "ρ", "heatmap_axes": True})]

    def generate_insights(self, result: dict) -> list:
        tests = [t for t in result["tests"] if t["status"] == "ok"]
        sentences = []
        significant = sorted([t for t in tests if t["significant"]], key=lambda t: abs(t["effect_size"]), reverse=True)
        sentences.append(f"{len(significant)} of {len(tests)} variable pairs showed a statistically significant "
                         f"association after correction.")
        outcome_pairs = [t for t in tests if "performance_rating" in (t["x"], t["y"])]
        for t in sorted(outcome_pairs, key=lambda t: abs(t["effect_size"]), reverse=True):
            sentences.append(describe_test_result(t))
        others = [t for t in significant if t not in outcome_pairs][:5]
        if others:
            sentences.append("Strongest other associations: " + "; ".join(
                f"{t['x_label']} and {t['y_label']} (ρ = {fmt_num(t['effect_size'])}, {t['effect_label']})"
                for t in others) + ".")
        return sentences
