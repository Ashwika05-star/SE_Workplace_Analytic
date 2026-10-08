"""AnalysisController — sequence diagram 'Perform Analysis' (DFD Level 2, process 4).

4.1 Select Analysis   -> start_analysis(type, source, filters)
4.2 Prepare           -> prepare_analysis_data(source, filters)   (database -> DataFrame)
4.3–4.5               -> the Analysis subclass (analysis/ package, no Flask/DB)
4.5 save (D4)         -> save_analysis_result

The two data sources are never combined (rule 5): each run loads exactly one, and the
saved result records which.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

import pandas as pd

from analysis import ANALYSIS_CLASSES
from analysis.filters import apply_filters, clean_filters
from app_core.extensions import db
from models import (
    AnalysisResult,
    Department,
    Employee,
    EmployeeDataset,
    EmployeeRecord,
    PerformanceReview,
    SystemSetting,
    WellBeingSurvey,
)
from models.survey import WELLBEING_ITEMS

from .result import ActionResult

DATA_SOURCES = ("historical", "survey")
RECORD_COLUMNS = [c.name for c in EmployeeRecord.__table__.columns if c.name not in ("id", "dataset_id")]


def analysis_settings() -> dict:
    """Statistical settings come from system settings (admin-configurable, Section 9.4)."""
    return {
        "alpha": float(SystemSetting.get("alpha", "0.05")),
        "correction_method": SystemSetting.get("correction_method", "benjamini_hochberg"),
        "min_sample_size": int(SystemSetting.get("min_sample_size", "30")),
        "min_group_size": int(SystemSetting.get("min_group_size", "5")),
    }


class AnalysisController:
    # ------------------------------------------------------------- 4.2 prepare
    def prepare_analysis_data(self, source: str, filters: Optional[dict] = None,
                              survey_period: Optional[str] = None) -> tuple[pd.DataFrame, dict]:
        """Load one data source into a DataFrame (snake_case columns, 0/1 for binaries) and
        apply the optional filters. Returns (df, meta) where meta describes what was used."""
        if source not in DATA_SOURCES:
            raise ValueError(f"Unknown data source: {source}")
        if source == "historical":
            df, meta = self._historical_frame()
        else:
            df, meta = self._survey_frame(survey_period)
        meta["rows_before_filters"] = int(len(df))
        df, notes = apply_filters(df, filters or {})
        meta["filters"] = clean_filters(filters or {})
        meta["filter_notes"] = notes
        return df.reset_index(drop=True), meta

    def _historical_frame(self) -> tuple[pd.DataFrame, dict]:
        dataset = db.session.scalar(db.select(EmployeeDataset).filter_by(is_active=True))
        if dataset is None:
            return pd.DataFrame(columns=RECORD_COLUMNS), {"source": "historical", "dataset_id": None,
                                                         "dataset_name": None}
        columns = [EmployeeRecord.__table__.c[name] for name in RECORD_COLUMNS]
        rows = db.session.execute(db.select(*columns).filter(EmployeeRecord.dataset_id == dataset.id)).all()
        df = pd.DataFrame([tuple(r) for r in rows], columns=RECORD_COLUMNS)
        for binary in ("attrition", "overtime"):
            df[binary] = df[binary].map({True: 1, False: 0})
        return df, {"source": "historical", "dataset_id": dataset.id, "dataset_name": dataset.name,
                    "cleaning_summary": _cleaning_summary(dataset)}

    def _survey_frame(self, survey_period: Optional[str]) -> tuple[pd.DataFrame, dict]:
        """One row per employee who answered the survey in the chosen period (default: current).
        Attrition = employee has since left; PerformanceRating = their latest review;
        YearsAtCompany = whole years since joining."""
        period = survey_period or SystemSetting.get("current_survey_period")
        latest_review = {}
        for review in db.session.scalars(db.select(PerformanceReview).order_by(PerformanceReview.review_period)):
            latest_review[review.employee_id] = review.rating
        rows = db.session.execute(
            db.select(WellBeingSurvey, Employee, Department)
            .join(Employee, WellBeingSurvey.employee_id == Employee.id)
            .join(Department, Employee.department_id == Department.id)
            .filter(WellBeingSurvey.survey_period == period)
        ).all()
        today = date.today()
        records = []
        for survey, employee, department in rows:
            record = {item: getattr(survey, item) for item in WELLBEING_ITEMS}
            end = employee.exit_date or today
            record.update({
                "overtime": int(survey.overtime),
                "attrition": int(employee.employment_status == "left"),
                "performance_rating": latest_review.get(employee.id),
                "job_level": employee.job_level,
                "department_name": department.name,
                "years_at_company": max(0, (end - employee.date_joined).days // 365),
            })
            records.append(record)
        columns = [*WELLBEING_ITEMS, "overtime", "attrition", "performance_rating", "job_level", "department_name",
                   "years_at_company"]
        df = pd.DataFrame(records, columns=columns)
        df["performance_rating"] = pd.to_numeric(df["performance_rating"], errors="coerce")
        return df, {"source": "survey", "dataset_id": None, "dataset_name": None, "survey_period": period}

    # ----------------------------------------------------------- 4.1 start
    def start_analysis(self, analysis_type: str, source: str, filters: Optional[dict], created_by: int,
                       survey_period: Optional[str] = None, save: bool = True,
                       stratify_factor: Optional[str] = None) -> ActionResult:
        """Run one analysis on one data source and (by default) save it to analysis_results (D4)."""
        if analysis_type not in ANALYSIS_CLASSES:
            return ActionResult(False, f"Unknown analysis type: {analysis_type}")
        if source not in DATA_SOURCES:
            return ActionResult(False, f"Unknown data source: {source}")
        df, meta = self.prepare_analysis_data(source, filters, survey_period)
        if source == "historical" and meta["dataset_id"] is None:
            return ActionResult(False, "No active dataset. Import a dataset and set it as active first.")
        settings = dict(analysis_settings(), data_source=source)
        if stratify_factor and analysis_type == "attrition":  # unknown factors are reported by the analysis
            settings["stratify_factor"] = stratify_factor
        result = ANALYSIS_CLASSES[analysis_type]().run(df, settings)
        result["notes"] = meta["filter_notes"] + result["notes"]
        result["meta"] = meta
        if not save:
            return ActionResult(True, "Analysis complete.", result)
        saved = self.save_analysis_result(result, meta, created_by)
        return ActionResult(True, f"{result['title']} complete (n = {result['n']}). Results saved.", saved)

    # ------------------------------------------------------------ 4.5 save
    def save_analysis_result(self, result: dict, meta: dict, created_by: int) -> dict:
        parameters = {"filters": meta["filters"], "alpha": result["settings"]["alpha"],
                      "correction_method": result["settings"]["correction_method"],
                      "min_sample_size": result["settings"]["min_sample_size"],
                      "min_group_size": result["settings"]["min_group_size"],
                      "survey_period": meta.get("survey_period"),
                      "stratify_factor": (result.get("stratified") or {}).get("factor")}
        insights = result.pop("insights")
        record = AnalysisResult(analysis_type=result["analysis_type"], data_source=meta["source"],
                                dataset_id=meta.get("dataset_id"), parameters=parameters, results=result,
                                insights=insights, sample_size=result["n"], created_by=created_by)
        db.session.add(record)
        db.session.commit()
        return record.to_dict()

    # ------------------------------------------------------------- queries
    def get_result(self, result_id: int) -> Optional[dict]:
        record = db.session.get(AnalysisResult, result_id)
        return record.to_dict() if record else None

    def list_results(self, limit: int = 50) -> list:
        records = db.session.scalars(db.select(AnalysisResult).order_by(AnalysisResult.created_at.desc())
                                     .limit(limit)).all()
        return [r.to_dict(include_results=False) for r in records]

    def filter_options(self) -> dict:
        """Choices for the filter form, read from the data (never hard-coded lists)."""
        dataset = db.session.scalar(db.select(EmployeeDataset).filter_by(is_active=True))
        historical_departments = []
        if dataset:
            historical_departments = sorted(db.session.scalars(
                db.select(EmployeeRecord.department_name).filter_by(dataset_id=dataset.id).distinct()))
        live_departments = sorted(db.session.scalars(db.select(Department.name)))
        periods = sorted(db.session.scalars(db.select(WellBeingSurvey.survey_period).distinct()), reverse=True)
        return {"historical_departments": historical_departments, "live_departments": live_departments,
                "survey_periods": periods, "active_dataset": dataset.to_dict() if dataset else None,
                "current_survey_period": SystemSetting.get("current_survey_period")}


def _cleaning_summary(dataset: EmployeeDataset) -> Optional[dict]:
    log = dataset.cleaning_log or {}
    if not log:
        return None
    return {"rows_before": log.get("rows_before"), "rows_after": log.get("rows_after"),
            "options_selected": log.get("options_selected", []),
            "steps": [{"label": s["label"], "removed": s["before"] - s["after"]} for s in log.get("steps", [])]}
