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
from analysis.base import SOURCE_LABELS
from analysis.benchmark import compare_with_benchmark as benchmark_comparison
from analysis.filters import apply_filters, clean_filters
from analysis.fingerprint import compare_inputs, compare_results, compute_fingerprint, fingerprint_inputs
from analysis.hotspots import benchmark_attrition_contrast, hotspot_map
from analysis.questions import QUESTIONS_BY_ID, QuestionAnalysis, list_questions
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
from utils.version import code_version

from .result import ActionResult

DATA_SOURCES = ("historical", "survey")
# Every analysis type that can be saved. The research question type is run through the wizard,
# so it is not on the normal analysis menu (ANALYSIS_CLASSES).
ALL_ANALYSES = {**ANALYSIS_CLASSES, "question": QuestionAnalysis}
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
                              survey_period: Optional[str] = None,
                              dataset_id: Optional[int] = None) -> tuple[pd.DataFrame, dict]:
        """Load one data source into a DataFrame (snake_case columns, 0/1 for binaries) and
        apply the optional filters. Returns (df, meta) where meta describes what was used.
        `dataset_id` selects a specific stored dataset (used by Reproduce); default = the active one."""
        if source not in DATA_SOURCES:
            raise ValueError(f"Unknown data source: {source}")
        if source == "historical":
            df, meta = self._historical_frame(dataset_id)
        else:
            df, meta = self._survey_frame(survey_period)
        meta["rows_before_filters"] = int(len(df))
        df, notes = apply_filters(df, filters or {})
        meta["filters"] = clean_filters(filters or {})
        meta["filter_notes"] = notes
        return df.reset_index(drop=True), meta

    def _historical_frame(self, dataset_id: Optional[int] = None) -> tuple[pd.DataFrame, dict]:
        dataset = (db.session.get(EmployeeDataset, dataset_id) if dataset_id is not None
                   else db.session.scalar(db.select(EmployeeDataset).filter_by(is_active=True)))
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
                       stratify_factor: Optional[str] = None, question_id: Optional[str] = None,
                       settings_override: Optional[dict] = None, dataset_id: Optional[int] = None) -> ActionResult:
        """Run one analysis on one data source and (by default) save it to analysis_results (D4).
        `settings_override` and `dataset_id` are used by Reproduce to repeat a run exactly."""
        if analysis_type not in ALL_ANALYSES:
            return ActionResult(False, f"Unknown analysis type: {analysis_type}")
        if analysis_type == "question" and question_id not in QUESTIONS_BY_ID:
            return ActionResult(False, f"Unknown research question: {question_id}")
        if source not in DATA_SOURCES:
            return ActionResult(False, f"Unknown data source: {source}")
        df, meta = self.prepare_analysis_data(source, filters, survey_period, dataset_id)
        if source == "historical" and meta["dataset_id"] is None:
            return ActionResult(False, "No active dataset. Import a dataset and set it as active first."
                                if dataset_id is None else "The dataset used by this result no longer exists.")
        settings = dict(settings_override or analysis_settings(), data_source=source)
        if stratify_factor and analysis_type == "attrition":  # unknown factors are reported by the analysis
            settings["stratify_factor"] = stratify_factor
        if analysis_type == "question":
            settings["question_id"] = question_id
        result = ALL_ANALYSES[analysis_type]().run(df, settings)
        result["notes"] = meta["filter_notes"] + result["notes"]
        result["meta"] = meta
        if not save:
            return ActionResult(True, "Analysis complete.", result)
        saved = self.save_analysis_result(result, meta, created_by)
        return ActionResult(True, f"{result['title']} complete (n = {result['n']}). Results saved.", saved)

    # ------------------------------------------------------------ 4.5 save
    def _parameters(self, result: dict, meta: dict) -> dict:
        return {"filters": meta["filters"], "alpha": result["settings"]["alpha"],
                "correction_method": result["settings"]["correction_method"],
                "min_sample_size": result["settings"]["min_sample_size"],
                "min_group_size": result["settings"]["min_group_size"],
                "survey_period": meta.get("survey_period"),
                "stratify_factor": (result.get("stratified") or {}).get("factor"),
                "question_id": (result.get("question") or {}).get("id"),
                "code_version": code_version()}

    def _fingerprint_inputs(self, analysis_type: str, source: str, dataset_id: Optional[int],
                            parameters: dict) -> dict:
        dataset = None
        if dataset_id is not None:
            record = db.session.get(EmployeeDataset, dataset_id)
            if record is not None:
                rows = db.session.scalar(db.select(db.func.count(EmployeeRecord.id)).filter_by(dataset_id=dataset_id))
                dataset = {"id": dataset_id, "row_count": rows, "cleaning_log": record.cleaning_log}
        return fingerprint_inputs(analysis_type, source, dataset, parameters, parameters.get("code_version") or code_version())

    def save_analysis_result(self, result: dict, meta: dict, created_by: int) -> dict:
        """Save the run (D4) with its reproducibility fingerprint: a SHA-256 of every input that
        determines the result, so anyone can later check that the same inputs give the same numbers."""
        parameters = self._parameters(result, meta)
        inputs = self._fingerprint_inputs(result["analysis_type"], meta["source"], meta.get("dataset_id"), parameters)
        parameters["fingerprint_inputs"] = inputs
        insights = result.pop("insights")
        record = AnalysisResult(analysis_type=result["analysis_type"], data_source=meta["source"],
                                dataset_id=meta.get("dataset_id"), parameters=parameters, results=result,
                                insights=insights, sample_size=result["n"], fingerprint=compute_fingerprint(inputs),
                                created_by=created_by)
        db.session.add(record)
        db.session.commit()
        return record.to_dict()

    # ------------------------------------------------------------ reproduce
    def reproduce_analysis(self, result_id: int) -> ActionResult:
        """Re-run a saved analysis with its stored parameters (same dataset, source, period,
        filters and statistical settings) without saving, then compare every value."""
        record = db.session.get(AnalysisResult, result_id)
        if record is None:
            return ActionResult(False, "Analysis result not found.")
        params = record.parameters or {}
        stored_settings = {k: params.get(k) for k in ("alpha", "correction_method", "min_sample_size", "min_group_size")}
        if None in stored_settings.values():
            stored_settings = analysis_settings()
        rerun = self.start_analysis(record.analysis_type, record.data_source, params.get("filters") or {}, 0,
                                    survey_period=params.get("survey_period"), save=False,
                                    stratify_factor=params.get("stratify_factor"), question_id=params.get("question_id"),
                                    settings_override=stored_settings, dataset_id=record.dataset_id)
        if not rerun.success:
            return ActionResult(False, f"Could not reproduce: {rerun.message}")
        new_result = rerun.data
        new_insights = new_result.pop("insights")
        now_params = dict(params, code_version=code_version())
        now_inputs = self._fingerprint_inputs(record.analysis_type, record.data_source, record.dataset_id, now_params)
        now_fingerprint = compute_fingerprint(now_inputs)
        values = compare_results({"results": record.results, "insights": record.insights},
                                 {"results": new_result, "insights": new_insights})
        inputs_diff = compare_inputs(params.get("fingerprint_inputs"), now_inputs)
        exact = values["difference_count"] == 0
        if exact and record.fingerprint == now_fingerprint:
            message = "Reproduced exactly: same inputs, same fingerprint and identical results."
        elif exact:
            message = ("Results reproduced exactly (every value identical); the fingerprint differs because these "
                       "inputs changed: " + ", ".join(d["input"] for d in inputs_diff) + ".")
        else:
            message = f"Not reproduced exactly: {values['difference_count']} value(s) differ from the saved result."
        return ActionResult(True, message, {
            "result_id": record.id, "exact": exact, "fingerprint_saved": record.fingerprint,
            "fingerprint_now": now_fingerprint, "fingerprint_match": record.fingerprint == now_fingerprint,
            "input_differences": inputs_diff, "values_compared": values["compared"],
            "difference_count": values["difference_count"], "differences": values["differences"]})

    # -------------------------------------------------- research questions
    def list_questions(self) -> list:
        return list_questions()

    def ask_research_question(self, question_id: str, source: str, filters: Optional[dict], created_by: int,
                              survey_period: Optional[str] = None) -> ActionResult:
        """Research Question Wizard: answer one predefined question and save it (type 'question')."""
        return self.start_analysis("question", source, filters, created_by, survey_period=survey_period,
                                   question_id=question_id)

    # ----------------------------------------------------- benchmark/hotspots
    def compare_with_benchmark(self, survey_period: Optional[str] = None) -> dict:
        """Live survey (one period) vs the active IBM dataset, item by item. Two separate samples."""
        survey, survey_meta = self.prepare_analysis_data("survey", {}, survey_period)
        historical, hist_meta = self.prepare_analysis_data("historical", {})
        result = benchmark_comparison(survey, historical, analysis_settings())
        result.update(survey_period=survey_meta["survey_period"], dataset_name=hist_meta.get("dataset_name"),
                      has_dataset=hist_meta["dataset_id"] is not None)
        return result

    def wellbeing_hotspots(self, source: str = "historical", survey_period: Optional[str] = None) -> dict:
        """Departments × six well-being factors (% low ratings), plus links to the latest saved
        attrition result and the IBM attrition-rate contrast for each factor. Descriptive only."""
        source = source if source in DATA_SOURCES else "historical"
        df, meta = self.prepare_analysis_data(source, {}, survey_period)
        data = hotspot_map(df, analysis_settings()["min_group_size"], SOURCE_LABELS[source])
        historical, hist_meta = self.prepare_analysis_data("historical", {})
        data.update(source=source, survey_period=meta.get("survey_period"), dataset_name=meta.get("dataset_name"),
                    contrast=benchmark_attrition_contrast(historical),
                    empty=source == "historical" and meta["dataset_id"] is None)
        latest = db.session.scalar(db.select(AnalysisResult).filter_by(analysis_type="attrition", data_source=source)
                                   .order_by(AnalysisResult.created_at.desc()))
        data["attrition_result_id"] = latest.id if latest else None
        return data

    # ------------------------------------------------------------- queries
    def get_result(self, result_id: int) -> Optional[dict]:
        record = db.session.get(AnalysisResult, result_id)
        return record.to_dict() if record else None

    def list_results(self, limit: int = 50, analysis_type: Optional[str] = None) -> list:
        query = db.select(AnalysisResult).order_by(AnalysisResult.created_at.desc())
        if analysis_type:
            query = query.filter_by(analysis_type=analysis_type)
        records = db.session.scalars(query.limit(limit)).all()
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
