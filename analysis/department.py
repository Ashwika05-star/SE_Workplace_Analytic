"""DepartmentComparison (use case 'Compare Departments') — per-department profile and
a chi-square test of Department × Attrition."""
from __future__ import annotations

from .base import Analysis
from .common import present_items, rate, wellbeing_index
from .insights import describe_test_result
from .variables import get


class DepartmentComparison(Analysis):
    analysis_type = "department"
    title = "Department comparison"

    def calculate_metrics(self) -> dict:
        df = self.df.copy()
        df["wellbeing_index"] = wellbeing_index(df)
        min_group = int(self.settings["min_group_size"])
        items = present_items(df)
        rows = []
        for name, group in df.dropna(subset=["department_name"]).groupby("department_name"):
            n = int(len(group))
            hidden = self.hide_small_groups() and n < min_group
            row = {"department": name, "n": n, "hidden": hidden}
            if not hidden:
                row["item_means"] = {i: _mean(group[i]) for i in items}
                row["wbi_mean"] = _mean(group["wellbeing_index"])
                row["performance_mean"] = _mean(group["performance_rating"]) if "performance_rating" in group else None
                if "attrition" in group and group["attrition"].notna().any():
                    att = group["attrition"].dropna().astype(int)
                    row["attrition_rate"] = rate(int(att.sum()), int(len(att)))
                if "overtime" in group and group["overtime"].notna().any():
                    ot = group["overtime"].dropna().astype(int)
                    row["overtime_percent"] = rate(int(ot.sum()), int(len(ot)))
            rows.append(row)
        return {"departments": rows, "items": [{"name": i, "label": get(i).label} for i in items]}

    def analyze_relationships(self) -> list:
        if not (self.has("department_name") and self.has("attrition")):
            return []
        return [self.stats.test_significance(self.df, get("department_name"), get("attrition"))]

    def extra_notes(self, result: dict) -> list:
        if any(r["hidden"] for r in result["metrics"]["departments"]):
            return [f"Departments with fewer than {self.settings['min_group_size']} survey responses are hidden "
                    "(insufficient responses) to protect anonymity."]
        return []

    def build_charts(self, result: dict) -> list:
        rows = [r for r in result["metrics"]["departments"] if not r["hidden"]]
        charts = []
        if rows and any(r.get("attrition_rate") is not None for r in rows):
            charts.append(self.chart("department-attrition", "Attrition rate by department (%)", "bar",
                                     {"x": [r["department"] for r in rows], "y": [r.get("attrition_rate") for r in rows],
                                      "x_title": "", "y_title": "Attrition rate (%)"}))
        if rows and any(r.get("wbi_mean") is not None for r in rows):
            charts.append(self.chart("department-wbi", "Mean Well-Being Index by department", "bar",
                                     {"x": [r["department"] for r in rows], "y": [r.get("wbi_mean") for r in rows],
                                      "x_title": "", "y_title": "Mean WBI (1–4)", "y_range": [0, 4]}))
        return charts

    def generate_insights(self, result: dict) -> list:
        rows = [r for r in result["metrics"]["departments"] if not r["hidden"] and r.get("attrition_rate") is not None]
        sentences = []
        if rows:
            high = max(rows, key=lambda r: r["attrition_rate"])
            low = min(rows, key=lambda r: r["attrition_rate"])
            sentences.append(f"The highest observed attrition rate was in {high['department']} "
                             f"({high['attrition_rate']:.1f}%, n = {high['n']}); the lowest was in {low['department']} "
                             f"({low['attrition_rate']:.1f}%, n = {low['n']}).")
        sentences += [describe_test_result(t) for t in result["tests"]]
        for t in result["tests"]:
            sentences += t.get("warnings", [])
        return sentences


def _mean(series):
    clean = series.dropna()
    return None if clean.empty else round(float(clean.astype(float).mean()), 3)
