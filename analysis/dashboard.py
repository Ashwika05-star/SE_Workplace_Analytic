"""HR dashboard KPIs and charts (Section 11). Pure pandas: the DashboardController loads the
data; this module only computes. Same DataFrame columns as the analyses."""
from __future__ import annotations

from typing import Optional

import pandas as pd

from .common import rate
from .variables import get
from .visualization import Visualization

KPI_MEANS = ("job_satisfaction", "environment_satisfaction", "work_life_balance", "job_involvement",
             "performance_rating")
SATISFACTION_ITEMS = ("job_satisfaction", "environment_satisfaction", "relationship_satisfaction")


def _mean(df: pd.DataFrame, column: str) -> Optional[float]:
    if column not in df.columns or df[column].dropna().empty:
        return None
    return round(float(df[column].dropna().astype(float).mean()), 2)


def compute_kpis(df: pd.DataFrame) -> dict:
    """Total employees, attrition count and rate, and the mean of each KPI variable."""
    attrition = df["attrition"].dropna().astype(int) if "attrition" in df.columns else pd.Series(dtype=int)
    kpis = {
        "total_employees": int(len(df)),
        "attrition_count": int(attrition.sum()),
        "attrition_rate": rate(int(attrition.sum()), int(len(attrition))),
    }
    for column in KPI_MEANS:
        kpis[f"mean_{column}"] = _mean(df, column)
    return kpis


def dashboard_charts(df: pd.DataFrame, min_group_size: int, hide_small_groups: bool) -> list:
    """Attrition distribution, satisfaction distribution, attrition rate by department."""
    viz = Visualization()
    charts = []
    if "attrition" in df.columns and df["attrition"].notna().any():
        attrition = df["attrition"].dropna().astype(int)
        charts.append({"id": "dash-attrition", "title": "Attrition distribution",
                       "figure": viz.generate_graph("bar", {"x": ["Stayed", "Left"],
                                                             "y": [int((attrition == 0).sum()), int(attrition.sum())],
                                                             "y_title": "Employees"})})
    items = [i for i in SATISFACTION_ITEMS if i in df.columns and df[i].notna().any()]
    if items:
        series = []
        for item in items:
            values = df[item].dropna().astype(int)
            series.append({"name": get(item).label,
                           "y": [rate(int((values == level).sum()), int(len(values))) for level in (1, 2, 3, 4)]})
        charts.append({"id": "dash-satisfaction", "title": "Satisfaction distribution (%)",
                       "figure": viz.generate_graph("grouped_bar", {
                           "x": ["1 Low", "2 Medium", "3 High", "4 Very High"], "series": series,
                           "y_title": "% of employees"})})
    by_dept = attrition_by_department(df, min_group_size, hide_small_groups)
    shown = [d for d in by_dept if not d["hidden"]]
    if shown:
        charts.append({"id": "dash-department", "title": "Attrition rate by department (%)",
                       "figure": viz.generate_graph("bar", {"x": [d["department"] for d in shown],
                                                             "y": [d["rate"] for d in shown],
                                                             "y_title": "Attrition rate (%)"})})
    return charts


def attrition_by_department(df: pd.DataFrame, min_group_size: int, hide_small_groups: bool) -> list:
    if "department_name" not in df.columns or "attrition" not in df.columns:
        return []
    rows = []
    for name, group in df.dropna(subset=["department_name", "attrition"]).groupby("department_name"):
        n = int(len(group))
        hidden = hide_small_groups and n < min_group_size
        left = int(group["attrition"].astype(int).sum())
        rows.append({"department": name, "n": n, "left": None if hidden else left,
                     "rate": None if hidden else rate(left, n), "hidden": hidden})
    return rows
