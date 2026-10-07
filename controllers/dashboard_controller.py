"""DashboardController — HR dashboard (Section 11) and the employee's own dashboard.

Returns plain dicts. KPI arithmetic lives in analysis/dashboard.py (pure pandas); this class
only loads the selected data source and applies the privacy rules.
"""
from __future__ import annotations

from typing import Optional

from analysis.base import SOURCE_LABELS
from analysis.dashboard import attrition_by_department, compute_kpis, dashboard_charts
from app_core.extensions import db
from models import User

from .analysis_controller import AnalysisController, analysis_settings


class DashboardController:
    def load_dashboard(self, source: str = "historical", filters: Optional[dict] = None) -> dict:
        """KPI cards + three charts for one data source (never combined)."""
        source = source if source in SOURCE_LABELS else "historical"
        controller = AnalysisController()
        df, meta = controller.prepare_analysis_data(source, filters or {})
        settings = analysis_settings()
        options = controller.filter_options()
        departments = options["historical_departments"] if source == "historical" else options["live_departments"]
        data = {"source": source, "source_label": SOURCE_LABELS[source], "filters": meta["filters"],
                "departments": departments, "dataset_name": meta.get("dataset_name"),
                "survey_period": meta.get("survey_period"), "n": int(len(df)), "empty": False,
                "empty_message": None, "kpis": None, "charts": [], "attrition_by_department": []}
        if source == "historical" and meta["dataset_id"] is None:
            data.update(empty=True, empty_message="Import a dataset to begin.")
            return data
        if df.empty:
            data.update(empty=True, empty_message="No records match this data source and filter." if source == "historical"
                        else f"No survey responses for {meta.get('survey_period')} yet.")
            return data
        hide = source == "survey"
        if hide and len(df) < settings["min_group_size"]:
            # Privacy (9.6): too few survey responses to show any aggregate.
            data.update(empty=True, empty_message=f"Insufficient responses: fewer than {settings['min_group_size']} "
                                                  "survey responses match, so results are hidden to protect anonymity.")
            return data
        data["kpis"] = compute_kpis(df)
        data["charts"] = dashboard_charts(df, settings["min_group_size"], hide)
        data["attrition_by_department"] = attrition_by_department(df, settings["min_group_size"], hide)
        return data

    def apply_filter(self, source: str, department: Optional[str]) -> dict:
        """Dashboard filter (sequence diagram 'View dashboard'): currently by department."""
        return self.load_dashboard(source, {"department": department} if department else {})

    def employee_dashboard(self, user_id: int) -> Optional[dict]:
        """Data for the employee's own dashboard — only their own record, never anyone else's."""
        user = db.session.get(User, user_id)
        if user is None:
            return None
        return {"user": user.to_dict(), "employee": user.employee.to_dict() if user.employee else None}
