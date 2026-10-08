"""AttritionAnalysis — stayed vs left for each well-being factor, OverTime, YearsAtCompany and
DistanceFromHome, plus the observed attrition rate at each level of each factor."""
from __future__ import annotations

from .base import Analysis
from .common import rate
from .insights import (
    CAUSATION_NOTE,
    check_language,
    describe_test_result,
    group_comparison_sentence,
    group_rate_sentence,
    ranking_sentence,
)
from .variables import WELLBEING_ITEMS, get

FACTORS = (*WELLBEING_ITEMS, "overtime", "years_at_company", "distance_from_home")
LEVEL_FACTORS = (*WELLBEING_ITEMS, "overtime")  # discrete levels -> a rate per level


class AttritionAnalysis(Analysis):
    analysis_type = "attrition"
    title = "Attrition analysis"

    def run(self, df, settings=None) -> dict:
        """Standard template-method run, plus the optional stratified analysis (Section 10):
        the chosen factor × Attrition test repeated within each Job Level."""
        result = super().run(df, settings)
        factor = self.settings.get("stratify_factor")
        if factor and result["inferential"]:
            result["stratified"] = self.stratify_by_job_level(factor)
            sentences = [check_language(f"Within Job Level {row['level']}: {describe_test_result(row)}")
                         for row in result["stratified"]["tests"]]
            result["insights"] = result["insights"][:-1] + sentences + [CAUSATION_NOTE]
            result["notes"].append(result["stratified"]["note"])
        return result

    def stratify_by_job_level(self, factor: str) -> dict:
        """Repeat one test inside each job level. Comparing like with like (same seniority)
        shows whether the overall association also holds within levels. These tests form
        their own correction family, separate from the main analysis."""
        if factor not in FACTORS or not self.has(factor) or not self.has("job_level"):
            return {"factor": factor, "label": factor, "tests": [],
                    "note": "Stratified analysis not available: the factor or Job Level is missing from this data."}
        rows = []
        for level, group in self.df.dropna(subset=["job_level"]).groupby("job_level"):
            test = self.stats.test_significance(group, get(factor), get("attrition"))
            test["level"] = int(level)
            rows.append(test)
        self.stats.apply_family_correction(rows)
        return {"factor": factor, "label": get(factor).label, "tests": rows,
                "note": f"Stratified analysis: {get(factor).label} × Attrition was repeated within each Job Level; "
                        "these tests form a separate correction family. Levels with groups smaller than the "
                        "minimum group size are reported as insufficient data."}

    def _factors(self) -> list:
        return [f for f in FACTORS if self.has(f)]

    def calculate_metrics(self) -> dict:
        df = self.df
        attrition = df["attrition"].dropna().astype(int) if self.has("attrition") else df.iloc[0:0, 0]
        left, n = int(attrition.sum()), int(len(attrition))
        metrics = {"attrition": {"n": n, "left": left, "stayed": n - left, "rate": rate(left, n)},
                   "rates_by_level": []}
        min_group = int(self.settings["min_group_size"])
        for factor in [f for f in LEVEL_FACTORS if self.has(f)]:
            variable = get(factor)
            levels = []
            for value, group in df.dropna(subset=[factor, "attrition"]).groupby(factor):
                group_n, group_left = int(len(group)), int(group["attrition"].astype(int).sum())
                hidden = self.hide_small_groups() and group_n < min_group
                levels.append({"value": int(value), "label": variable.value_label(value), "n": group_n,
                               "left": None if hidden else group_left,
                               "rate": None if hidden else rate(group_left, group_n), "hidden": hidden})
            metrics["rates_by_level"].append({"variable": factor, "label": variable.label, "levels": levels})
        return metrics

    def analyze_relationships(self) -> list:
        outcome = get("attrition")
        return [self.stats.test_significance(self.df, get(f), outcome) for f in self._factors()]

    def build_charts(self, result: dict) -> list:
        a = result["metrics"]["attrition"]
        charts = [self.chart("attrition-distribution", "Attrition distribution", "bar",
                             {"x": ["Stayed", "Left"], "y": [a["stayed"], a["left"]],
                              "x_title": "", "y_title": "Employees"})]
        items = [r for r in result["metrics"]["rates_by_level"] if r["variable"] in WELLBEING_ITEMS]
        if items:
            charts.append(self.chart("attrition-rate-by-level", "Attrition rate by response level (%)", "grouped_bar",
                                     {"x": ["1", "2", "3", "4"],
                                      "series": [{"name": r["label"],
                                                  "y": [next((lv["rate"] for lv in r["levels"] if lv["value"] == v), None)
                                                        for v in (1, 2, 3, 4)]} for r in items],
                                      "x_title": "Response level (1 = lowest, 4 = highest)",
                                      "y_title": "Attrition rate (%)"}))
        overtime = next((r for r in result["metrics"]["rates_by_level"] if r["variable"] == "overtime"), None)
        if overtime:
            charts.append(self.chart("attrition-rate-overtime", "Attrition rate by OverTime (%)", "bar",
                                     {"x": [lv["label"] for lv in overtime["levels"]],
                                      "y": [lv["rate"] for lv in overtime["levels"]],
                                      "x_title": "OverTime", "y_title": "Attrition rate (%)"}))
        return charts

    def generate_insights(self, result: dict) -> list:
        a = result["metrics"]["attrition"]
        sentences = []
        if a["n"]:
            sentences.append(f"The observed attrition rate was {a['rate']:.1f}% ({a['left']} of {a['n']} employees left).")
        for row in result["metrics"]["rates_by_level"]:
            if row["variable"] == "overtime":
                sentences += [group_rate_sentence("OverTime", lv["label"], lv["rate"], lv["n"]) for lv in row["levels"]]
            elif row["levels"]:
                for lv in (row["levels"][0], row["levels"][-1]):
                    sentences.append(group_rate_sentence(row["label"], lv["label"], lv["rate"], lv["n"]))
        for test in result["tests"]:
            sentences.append(describe_test_result(test))
            comparison = group_comparison_sentence(test, ("employees who left", "employees who stayed"))
            if comparison and test["status"] == "ok":
                sentences.append(comparison)
        ranking = ranking_sentence(result["tests"], "Attrition")
        if ranking:
            sentences.append(ranking)
        return sentences
