"""Live survey data (D2): well-being surveys and free-text feedback."""
from app_core.extensions import db

from ._helpers import now

# The five 1–4 well-being items (same names as the IBM columns, in snake_case).
WELLBEING_ITEMS = (
    "environment_satisfaction",
    "job_satisfaction",
    "relationship_satisfaction",
    "work_life_balance",
    "job_involvement",
)


class WellBeingSurvey(db.Model):
    __tablename__ = "wellbeing_surveys"
    __table_args__ = (
        db.UniqueConstraint("employee_id", "survey_period", name="uq_survey_employee_period"),
        *(
            db.CheckConstraint(f"{item} BETWEEN 1 AND 4", name=f"ck_survey_{item}")
            for item in WELLBEING_ITEMS
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    survey_period = db.Column(db.String(10), nullable=False)
    environment_satisfaction = db.Column(db.Integer, nullable=False)
    job_satisfaction = db.Column(db.Integer, nullable=False)
    relationship_satisfaction = db.Column(db.Integer, nullable=False)
    work_life_balance = db.Column(db.Integer, nullable=False)
    job_involvement = db.Column(db.Integer, nullable=False)
    overtime = db.Column(db.Boolean, nullable=False)
    submitted_at = db.Column(db.DateTime, nullable=False, default=now)

    employee = db.relationship("Employee", back_populates="surveys")


class EmployeeFeedback(db.Model):
    """Free-text feedback to HR. Deliberately not used in any statistics."""

    __tablename__ = "employee_feedback"
    __table_args__ = (
        db.CheckConstraint("status IN ('new','reviewed')", name="ck_feedback_status"),
    )

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    category = db.Column(db.String(50), nullable=False)
    message = db.Column(db.Text, nullable=False)
    submitted_at = db.Column(db.DateTime, nullable=False, default=now)
    status = db.Column(db.String(10), nullable=False, default="new")

    employee = db.relationship("Employee", back_populates="feedback")
