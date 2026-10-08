"""ReportController — sequence diagram 'Generate Report' (Section 12).

request_report -> compile_results_and_insights -> (reports/ builds the PDF) -> save_report_record (D5).
Access rules: HR reports are for HR; a personal report can only be generated and downloaded by
the employee it belongs to.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from flask import current_app

from app_core.extensions import db
from models import ROLE_EMPLOYEE, ROLE_HR, AnalysisResult, PerformanceReview, Report, SystemSetting, User, WellBeingSurvey
from reports.employee_report import build_employee_report
from reports.hr_report import build_hr_report, descriptive_tables, results_table_rows

from .result import ActionResult

CORRECTION_NAMES = {"benjamini_hochberg": "Benjamini–Hochberg (false discovery rate)", "bonferroni": "Bonferroni"}


class ReportController:
    # -------------------------------------------------------------- compile
    def compile_results_and_insights(self, analysis_result_id: int, generated_by: str) -> Optional[dict]:
        """Everything the HR report shows, as plain data, from one saved AnalysisResult."""
        record = db.session.get(AnalysisResult, analysis_result_id)
        if record is None:
            return None
        saved = record.to_dict()
        result, params = saved["results"], saved["parameters"] or {}
        meta = result.get("meta", {})
        tests = result.get("tests", [])
        filters = params.get("filters") or {}
        cleaning = meta.get("cleaning_summary")
        cleaning_text = "Not applicable (live survey data)." if saved["data_source"] == "survey" else (
            f"{cleaning['rows_before']} rows in the file, {cleaning['rows_after']} stored; options: "
            + (", ".join(cleaning["options_selected"]).replace("_", " ") or "none") if cleaning else "No cleaning log.")
        methodology = [
            ("Analysis", result["title"]),
            ("Data source", result["data_source_label"]),
            ("Dataset" if saved["data_source"] == "historical" else "Survey period",
             saved["dataset_name"] if saved["data_source"] == "historical" else params.get("survey_period")),
            ("Sample size (n)", saved["sample_size"]),
            ("Filters", "; ".join(f"{k.replace('_', ' ')}: {v}" for k, v in filters.items()) or "None"),
            ("Cleaning summary", cleaning_text),
            ("Tests used", ", ".join(sorted({t["test_label"] for t in tests})) or "Descriptive statistics only"),
            ("Significance level α", params.get("alpha")),
            ("Correction method", CORRECTION_NAMES.get(params.get("correction_method"), params.get("correction_method"))),
            ("Analysis run", f"{saved['created_at']} by {saved['creator_name']}"),
            ("Reproducibility fingerprint", (f"{saved['fingerprint']} (code version {params.get('code_version')})"
                                            if saved.get("fingerprint") else "Not recorded (result saved before Phase 11)")),
        ]
        if result.get("question"):
            methodology.insert(0, ("Research question", result["question"]["text"]))
        limitations = []
        if saved["data_source"] == "historical":
            limitations.append("The historical data is the IBM HR Analytics dataset, which is synthetic benchmark data "
                               "created for teaching; findings may not reflect any real organisation.")
        else:
            limitations.append("Live survey samples are small; groups below the minimum group size are hidden and "
                               "inferential tests need the minimum sample size.")
        limitations.append("All results describe associations in the selected data and do not establish causation.")
        if len(result.get("metrics", {}).get("distinct_ratings", [])) == 2 or any(
                "PerformanceRating" in n and "two distinct values" in n for n in result.get("notes", [])):
            limitations.append("PerformanceRating has very limited variance (only two values), so associations with "
                               "performance are expected to be weak and hard to detect.")
        alpha = result.get("metrics", {}).get("cronbach_alpha")
        if alpha and not alpha.get("acceptable"):
            limitations.append(f"Cronbach's alpha is {alpha['alpha']:.2f} (< 0.7), so the Well-Being Index is a "
                               "descriptive summary only.")
        return {
            "organization": SystemSetting.get("organization_name", "Organization"),
            "title": f"{result['title']} report",
            "data_source_label": result["data_source_label"],
            "generated": f"Generated {datetime.now():%Y-%m-%d %H:%M} by {generated_by}",
            "n": saved["sample_size"],
            "methodology": methodology,
            "notes": result.get("notes", []),
            "tables": descriptive_tables(result),
            "test_rows": results_table_rows(tests),
            "charts": result.get("charts", []),
            "insights": saved["insights"] or [],
            "limitations": limitations,
        }

    def _compile_employee(self, user: User) -> Optional[dict]:
        employee = user.employee
        if employee is None:
            return None
        surveys = db.session.scalars(db.select(WellBeingSurvey).filter_by(employee_id=employee.id)
                                     .order_by(WellBeingSurvey.survey_period)).all()
        reviews = db.session.scalars(db.select(PerformanceReview).filter_by(employee_id=employee.id)
                                     .order_by(PerformanceReview.review_period)).all()
        return {"organization": SystemSetting.get("organization_name", "Organization"),
                "generated": f"Generated {datetime.now():%Y-%m-%d %H:%M}",
                "employee": employee.to_dict(), "surveys": [s.to_dict() for s in surveys],
                "reviews": [r.to_dict() for r in reviews]}

    # -------------------------------------------------------------- request
    def request_report(self, report_type: str, user_id: int, analysis_result_id: Optional[int] = None) -> ActionResult:
        user = db.session.get(User, user_id)
        if user is None:
            return ActionResult(False, "Unknown user.")
        if report_type == "hr_analysis":
            if user.role != ROLE_HR:
                return ActionResult(False, "Only HR can generate analysis reports.")
            content = self.compile_results_and_insights(analysis_result_id, user.full_name)
            if content is None:
                return ActionResult(False, "Analysis result not found.")
            pdf, employee_id = build_hr_report(content), None
        elif report_type == "employee_personal":
            if user.role != ROLE_EMPLOYEE:
                return ActionResult(False, "Only an employee can generate their personal report.")
            content = self._compile_employee(user)
            if content is None:
                return ActionResult(False, "No employee record is linked to your account.")
            pdf, employee_id, analysis_result_id = build_employee_report(content), user.employee.id, None
        else:
            return ActionResult(False, "Unknown report type.")
        record = self.save_report_record(report_type, pdf, user.id, analysis_result_id, employee_id)
        return ActionResult(True, "Report generated.", record)

    def save_report_record(self, report_type: str, pdf: bytes, generated_by: int, analysis_result_id: Optional[int],
                           employee_id: Optional[int]) -> dict:
        folder = Path(current_app.config["REPORT_DIR"])
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / f"{report_type}_{datetime.now():%Y%m%d_%H%M%S_%f}.pdf"
        path.write_bytes(pdf)
        record = Report(report_type=report_type, analysis_result_id=analysis_result_id, employee_id=employee_id,
                        file_path=str(path), generated_by=generated_by)
        db.session.add(record)
        db.session.commit()
        return record.to_dict()

    # -------------------------------------------------------------- access
    def report_for_download(self, report_id: int, user_id: int) -> tuple[Optional[Path], str]:
        """Return (path, '') if this user may download the report, else (None, reason).
        reason is 'not_found' or 'forbidden' so the route can answer 404 or 403."""
        report, user = db.session.get(Report, report_id), db.session.get(User, user_id)
        if report is None or not Path(report.file_path).is_file():
            return None, "not_found"
        if report.report_type == "hr_analysis" and user.role == ROLE_HR:
            return Path(report.file_path), ""
        if (report.report_type == "employee_personal" and user.role == ROLE_EMPLOYEE and user.employee
                and report.employee_id == user.employee.id):
            return Path(report.file_path), ""
        return None, "forbidden"

    def list_reports(self, user_id: int) -> list:
        user = db.session.get(User, user_id)
        query = db.select(Report).order_by(Report.created_at.desc())
        if user.role == ROLE_HR:
            query = query.filter_by(report_type="hr_analysis")
        elif user.role == ROLE_EMPLOYEE and user.employee:
            query = query.filter_by(report_type="employee_personal", employee_id=user.employee.id)
        else:
            return []
        return [r.to_dict() for r in db.session.scalars(query)]
