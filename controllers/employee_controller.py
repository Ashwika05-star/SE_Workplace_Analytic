"""EmployeeController — HR management of live employees (sequence diagram 'Manage Employees'),
performance reviews, and the HR feedback inbox. Returns plain dicts / ActionResult."""
from __future__ import annotations

import re
from datetime import date
from typing import Optional

from sqlalchemy.exc import IntegrityError

from app_core.extensions import db
from models import Department, Employee, EmployeeFeedback, PerformanceReview, Report, SystemSetting, WellBeingSurvey

from .result import ActionResult

PERIOD_PATTERN = re.compile(r"^\d{4}-Q[1-4]$")
NOT_FOUND = "Employee not found."


class EmployeeController:
    # --------------------------------------------------------------- queries
    def list_employees(self, status: Optional[str] = None) -> list:
        query = db.select(Employee).order_by(Employee.employee_code)
        if status in ("active", "left"):
            query = query.filter_by(employment_status=status)
        return [e.to_dict() for e in db.session.scalars(query)]

    def department_choices(self) -> list:
        return [(d.id, d.name) for d in db.session.scalars(db.select(Department).order_by(Department.name))]

    def view_employee_details(self, employee_id: int) -> Optional[dict]:
        """Profile, account status, survey participation and reviews.

        Individual survey ANSWERS are deliberately not shown to HR: survey results are only
        reported as aggregates, so employees can answer honestly (Section 9.6 privacy).
        """
        employee = db.session.get(Employee, employee_id)
        if employee is None:
            return None
        surveys = db.session.scalars(db.select(WellBeingSurvey).filter_by(employee_id=employee_id)
                                     .order_by(WellBeingSurvey.survey_period.desc())).all()
        reviews = db.session.scalars(db.select(PerformanceReview).filter_by(employee_id=employee_id)
                                     .order_by(PerformanceReview.review_period.desc())).all()
        return {
            "employee": employee.to_dict(),
            "account": employee.user.to_dict() if employee.user else None,
            "survey_periods": [{"survey_period": s.survey_period, "submitted_at": s.to_dict()["submitted_at"]}
                               for s in surveys],
            "reviews": [r.to_dict() for r in reviews],
            "feedback_count": db.session.scalar(db.select(db.func.count(EmployeeFeedback.id))
                                                .filter_by(employee_id=employee_id)),
            "current_review_period": SystemSetting.get("current_survey_period"),
        }

    # ------------------------------------------------------------ validation
    def _validate(self, values: dict) -> list:
        errors = []
        if not (values.get("full_name") or "").strip():
            errors.append("Full name is required.")
        if db.session.get(Department, values.get("department_id")) is None:
            errors.append("Choose a valid department.")
        if not (values.get("job_role") or "").strip():
            errors.append("Job role is required.")
        try:
            if not 1 <= int(values.get("job_level")) <= 5:
                errors.append("Job level must be between 1 and 5.")
        except (TypeError, ValueError):
            errors.append("Job level must be between 1 and 5.")
        joined = values.get("date_joined")
        if not isinstance(joined, date):
            errors.append("Date joined is required.")
        elif joined > date.today():
            errors.append("Date joined cannot be in the future.")
        status = values.get("employment_status", "active")
        exit_date = values.get("exit_date")
        if status not in ("active", "left"):
            errors.append("Employment status must be active or left.")
        elif status == "left" and not isinstance(exit_date, date):
            errors.append("An exit date is required when the employee has left.")
        elif status == "left" and isinstance(joined, date) and exit_date < joined:
            errors.append("Exit date cannot be before the date joined.")
        return errors

    # ------------------------------------------------------------------ CRUD
    def add_employee(self, values: dict) -> ActionResult:
        """Create an employee and generate their one-time registration code (EMP-0001 ...)."""
        values = dict(values, employment_status="active", exit_date=None)
        errors = self._validate(values)
        if errors:
            return ActionResult(False, " ".join(errors), {"errors": errors})
        employee = Employee(employee_code=Employee.next_employee_code(), full_name=values["full_name"].strip(),
                            department_id=values["department_id"], job_role=values["job_role"].strip(),
                            job_level=int(values["job_level"]), date_joined=values["date_joined"],
                            employment_status="active")
        db.session.add(employee)
        db.session.commit()
        return ActionResult(True, f"Employee {employee.full_name} added with code {employee.employee_code}. "
                                  "Give this code to the employee so they can register.", employee.to_dict())

    def update_employee(self, employee_id: int, values: dict) -> ActionResult:
        employee = db.session.get(Employee, employee_id)
        if employee is None:
            return ActionResult(False, NOT_FOUND)
        errors = self._validate(values)
        if errors:
            return ActionResult(False, " ".join(errors), {"errors": errors})
        employee.full_name = values["full_name"].strip()
        employee.department_id = values["department_id"]
        employee.job_role = values["job_role"].strip()
        employee.job_level = int(values["job_level"])
        employee.date_joined = values["date_joined"]
        employee.employment_status = values["employment_status"]
        employee.exit_date = values["exit_date"] if values["employment_status"] == "left" else None
        db.session.commit()
        return ActionResult(True, f"Employee {employee.employee_code} updated.", employee.to_dict())

    def delete_employee(self, employee_id: int) -> ActionResult:
        """Only records created by mistake can be deleted. Once an employee has an account,
        surveys, reviews, feedback or reports, deleting would destroy history, so HR marks
        them as 'left' instead."""
        employee = db.session.get(Employee, employee_id)
        if employee is None:
            return ActionResult(False, NOT_FOUND)
        linked = {
            "an account": employee.user_id is not None,
            "survey responses": bool(employee.surveys),
            "performance reviews": bool(employee.performance_reviews),
            "feedback": bool(employee.feedback),
            "reports": db.session.scalar(db.select(db.func.count(Report.id)).filter_by(employee_id=employee_id)) > 0,
        }
        reasons = [name for name, present in linked.items() if present]
        if reasons:
            return ActionResult(False, f"Cannot delete {employee.employee_code}: it has {', '.join(reasons)}. "
                                       "Mark the employee as 'left' instead.")
        code = employee.employee_code
        db.session.delete(employee)
        db.session.commit()
        return ActionResult(True, f"Employee {code} deleted.")

    # --------------------------------------------------------------- reviews
    def add_performance_review(self, employee_id: int, review_period: str, rating: int, comments: Optional[str],
                               reviewer_id: int) -> ActionResult:
        employee = db.session.get(Employee, employee_id)
        if employee is None:
            return ActionResult(False, NOT_FOUND)
        period = (review_period or "").strip().upper()
        if not PERIOD_PATTERN.match(period):
            return ActionResult(False, "Review period must look like 2026-Q4.")
        try:
            rating = int(rating)
        except (TypeError, ValueError):
            rating = 0
        if not 1 <= rating <= 4:
            return ActionResult(False, "Rating must be between 1 and 4.")
        review = PerformanceReview(employee_id=employee_id, review_period=period, rating=rating,
                                   comments=(comments or "").strip() or None, reviewed_by=reviewer_id)
        db.session.add(review)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            return ActionResult(False, f"{employee.employee_code} already has a review for {period}.")
        return ActionResult(True, f"Review for {period} saved.", review.to_dict())

    # -------------------------------------------------------------- feedback
    def list_feedback(self, status: Optional[str] = None) -> list:
        query = db.select(EmployeeFeedback).order_by(EmployeeFeedback.submitted_at.desc())
        if status in ("new", "reviewed"):
            query = query.filter_by(status=status)
        return [f.to_dict() for f in db.session.scalars(query)]

    def mark_feedback_reviewed(self, feedback_id: int) -> ActionResult:
        item = db.session.get(EmployeeFeedback, feedback_id)
        if item is None:
            return ActionResult(False, "Feedback not found.")
        item.status = "reviewed"
        db.session.commit()
        return ActionResult(True, "Feedback marked as reviewed.", item.to_dict())
