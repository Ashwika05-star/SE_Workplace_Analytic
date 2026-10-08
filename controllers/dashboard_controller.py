"""DashboardController — HR dashboard (Section 11) and the employee's own dashboard.

Returns plain dicts. KPI arithmetic lives in analysis/dashboard.py (pure pandas); this class
only loads the selected data source and applies the privacy rules.
"""
from __future__ import annotations

from typing import Optional

from analysis.base import SOURCE_LABELS
from analysis.dashboard import attrition_by_department, compute_kpis, dashboard_charts
from analysis.variables import WELLBEING_ITEMS, get
from analysis.visualization import Visualization
from app_core.extensions import db
from models import PerformanceReview, SystemSetting, User, WellBeingSurvey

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
        """The employee's own dashboard: profile, survey status, latest scores + WBI, history,
        performance reviews. Only their own records are read; organisation averages are added
        only when at least min_group_size colleagues answered (privacy, Section 11)."""
        from .survey_controller import SurveyController  # local import: avoids a controller import cycle

        user = db.session.get(User, user_id)
        if user is None:
            return None
        employee = user.employee
        data = {"user": user.to_dict(), "employee": employee.to_dict() if employee else None,
                "survey": SurveyController().request_survey(user_id), "latest": None, "history": [],
                "history_chart": None, "reviews": [], "performance_summary": None, "org": None}
        if employee is None:
            return data
        surveys = db.session.scalars(db.select(WellBeingSurvey).filter_by(employee_id=employee.id)
                                     .order_by(WellBeingSurvey.survey_period)).all()
        data["history"] = [s.to_dict() for s in surveys]
        reviews = db.session.scalars(db.select(PerformanceReview).filter_by(employee_id=employee.id)
                                     .order_by(PerformanceReview.review_period.desc())).all()
        data["reviews"] = [r.to_dict() for r in reviews]
        if reviews:
            data["performance_summary"] = {"count": len(reviews), "latest_period": reviews[0].review_period,
                                           "latest_rating": reviews[0].rating,
                                           "average_rating": round(sum(r.rating for r in reviews) / len(reviews), 2)}
        if surveys:
            latest = surveys[-1]
            data["org"] = self._organisation_averages(latest.survey_period)
            data["latest"] = {
                "period": latest.survey_period, "wellbeing_index": latest.wellbeing_index, "overtime": latest.overtime,
                "items": [{"name": item, "label": get(item).label, "value": getattr(latest, item),
                           "value_label": get(item).value_label(getattr(latest, item)),
                           "org_mean": (data["org"]["item_means"][item] if data["org"]["available"] else None)}
                          for item in WELLBEING_ITEMS],
            }
            data["history_chart"] = Visualization().generate_graph("bar", {
                "x": [s.survey_period for s in surveys], "y": [s.wellbeing_index for s in surveys],
                "x_title": "Survey period", "y_title": "Your Well-Being Index (1–4)", "y_range": [0, 4]})
        return data

    def _organisation_averages(self, period: str) -> dict:
        responses = db.session.scalars(db.select(WellBeingSurvey).filter_by(survey_period=period)).all()
        minimum = int(SystemSetting.get("min_group_size", "5"))
        if len(responses) < minimum:
            return {"available": False, "n": None, "period": period,
                    "message": f"Organisation averages are shown once at least {minimum} colleagues have answered "
                               f"the survey for {period}."}
        return {"available": True, "n": len(responses), "period": period,
                "item_means": {item: round(sum(getattr(r, item) for r in responses) / len(responses), 2)
                               for item in WELLBEING_ITEMS},
                "wbi_mean": round(sum(r.wellbeing_index for r in responses) / len(responses), 2)}
