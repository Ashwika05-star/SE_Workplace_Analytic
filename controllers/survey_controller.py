"""SurveyController — sequence diagram 'Submit Well-being Survey' and employee feedback.

request_survey -> get_survey_items -> submit_survey -> validate_responses ->
store_survey_response -> calculate_wellbeing_score. Returns plain dicts / ActionResult.
"""
from __future__ import annotations

from typing import Optional

from sqlalchemy.exc import IntegrityError

from analysis.variables import OVERTIME_QUESTION, SURVEY_QUESTIONS, WELLBEING_ITEMS, get
from app_core.extensions import db
from models import EmployeeFeedback, SystemSetting, User, WellBeingSurvey

from .result import ActionResult

FEEDBACK_CATEGORIES = ("Workload", "Work environment", "Management", "Career development", "Other")


class SurveyController:
    def _employee(self, user_id: int):
        user = db.session.get(User, user_id)
        return user.employee if user else None

    @staticmethod
    def get_survey_items() -> list:
        """The fixed questions with their 1–4 scale labels, plus the overtime question."""
        items = [{"name": item, "label": get(item).label, "question": SURVEY_QUESTIONS[item], "type": "scale",
                  "options": [{"value": v, "label": f"{v} — {text}"} for v, text in get(item).scale_labels.items()]}
                 for item in WELLBEING_ITEMS]
        items.append({"name": "overtime", "label": "OverTime", "question": OVERTIME_QUESTION, "type": "yes_no",
                      "options": [{"value": 1, "label": "Yes"}, {"value": 0, "label": "No"}]})
        return items

    def request_survey(self, user_id: int) -> dict:
        """Can this employee answer the survey now? status: open | submitted | closed | unavailable."""
        period = SystemSetting.get("current_survey_period")
        employee = self._employee(user_id)
        data = {"period": period, "items": self.get_survey_items(), "status": "open", "message": None,
                "response": None}
        if employee is None:
            data.update(status="unavailable", message="No employee record is linked to your account.")
        elif employee.employment_status != "active":
            data.update(status="unavailable", message="Only current employees can answer the survey.")
        elif existing := db.session.scalar(db.select(WellBeingSurvey).filter_by(employee_id=employee.id,
                                                                               survey_period=period)):
            data.update(status="submitted", message=f"You have already answered the survey for {period}. Thank you.",
                        response=existing.to_dict())
        elif SystemSetting.get("survey_open", "true") != "true":
            data.update(status="closed", message="The survey is currently closed.")
        return data

    def validate_responses(self, answers: dict) -> list:
        """Every item must be answered with 1–4 and overtime with yes/no. Nothing is filled in."""
        errors = []
        for item in WELLBEING_ITEMS:
            try:
                value = int(answers.get(item))
            except (TypeError, ValueError):
                value = None
            if value not in (1, 2, 3, 4):
                errors.append(f"Please answer: {get(item).label} (1–4).")
        if answers.get("overtime") not in (0, 1, "0", "1", True, False):
            errors.append("Please answer the overtime question (Yes or No).")
        return errors

    def calculate_wellbeing_score(self, answers: dict) -> float:
        """WBI = mean of the five 1–4 items (overtime excluded)."""
        return round(sum(int(answers[item]) for item in WELLBEING_ITEMS) / len(WELLBEING_ITEMS), 2)

    def store_survey_response(self, employee_id: int, period: str, answers: dict) -> WellBeingSurvey:
        response = WellBeingSurvey(employee_id=employee_id, survey_period=period,
                                   overtime=str(answers["overtime"]) in ("1", "True"),
                                   **{item: int(answers[item]) for item in WELLBEING_ITEMS})
        db.session.add(response)
        db.session.commit()
        return response

    def submit_survey(self, user_id: int, answers: dict) -> ActionResult:
        status = self.request_survey(user_id)
        if status["status"] != "open":
            return ActionResult(False, status["message"])
        errors = self.validate_responses(answers)
        if errors:
            return ActionResult(False, " ".join(errors), {"errors": errors})
        employee = self._employee(user_id)
        try:
            response = self.store_survey_response(employee.id, status["period"], answers)
        except IntegrityError:  # submitted twice at the same moment: the UNIQUE constraint decides
            db.session.rollback()
            return ActionResult(False, f"You have already answered the survey for {status['period']}.")
        wbi = self.calculate_wellbeing_score(answers)
        return ActionResult(True, f"Thank you. Your survey for {status['period']} was submitted "
                                  f"(your Well-Being Index: {wbi:.2f}).", response.to_dict())

    # ------------------------------------------------------------- feedback
    def submit_feedback(self, user_id: int, category: str, message: str) -> ActionResult:
        employee = self._employee(user_id)
        if employee is None:
            return ActionResult(False, "No employee record is linked to your account.")
        message = (message or "").strip()
        if category not in FEEDBACK_CATEGORIES:
            return ActionResult(False, "Choose a feedback category.")
        if not 5 <= len(message) <= 2000:
            return ActionResult(False, "Feedback must be between 5 and 2000 characters.")
        item = EmployeeFeedback(employee_id=employee.id, category=category, message=message)
        db.session.add(item)
        db.session.commit()
        return ActionResult(True, "Thank you. Your feedback was sent to HR.", item.to_dict())

    def my_feedback(self, user_id: int) -> list:
        employee = self._employee(user_id)
        if employee is None:
            return []
        items = db.session.scalars(db.select(EmployeeFeedback).filter_by(employee_id=employee.id)
                                   .order_by(EmployeeFeedback.submitted_at.desc()))
        return [i.to_dict() for i in items]
