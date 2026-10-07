"""Employee entity (D1) — a person in the live organization."""
from __future__ import annotations

from sqlalchemy import func

from app_core.extensions import db

from ._helpers import iso, now


class Employee(db.Model):
    __tablename__ = "employees"
    __table_args__ = (
        db.CheckConstraint("job_level BETWEEN 1 AND 5", name="ck_employees_job_level"),
        db.CheckConstraint(
            "employment_status IN ('active','left')", name="ck_employees_status"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    employee_code = db.Column(db.String(20), unique=True, nullable=False)
    # unique + nullable = "0..1 account per employee": an employee may not have
    # registered yet, and one account can never be linked to two employees.
    user_id = db.Column(db.Integer, db.ForeignKey("users.id"), unique=True, nullable=True)
    full_name = db.Column(db.String(120), nullable=False)
    department_id = db.Column(db.Integer, db.ForeignKey("departments.id"), nullable=False)
    job_role = db.Column(db.String(100), nullable=False)
    job_level = db.Column(db.Integer, nullable=False)
    date_joined = db.Column(db.Date, nullable=False)
    employment_status = db.Column(db.String(10), nullable=False, default="active")
    exit_date = db.Column(db.Date, nullable=True)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)

    user = db.relationship("User", back_populates="employee")
    department = db.relationship("Department", back_populates="employees")
    surveys = db.relationship("WellBeingSurvey", back_populates="employee")
    feedback = db.relationship("EmployeeFeedback", back_populates="employee")
    performance_reviews = db.relationship("PerformanceReview", back_populates="employee")

    @staticmethod
    def next_employee_code() -> str:
        """Generate the next sequential code, e.g. EMP-0001, EMP-0002.

        Based on the highest numeric suffix already used, so codes stay unique even
        if earlier employees are removed.
        """
        codes = db.session.scalars(db.select(Employee.employee_code)).all()
        numbers = [int(c.split("-")[1]) for c in codes if c.startswith("EMP-") and c[4:].isdigit()]
        return f"EMP-{(max(numbers) if numbers else 0) + 1:04d}"

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "employee_code": self.employee_code,
            "user_id": self.user_id,
            "has_account": self.user_id is not None,
            "full_name": self.full_name,
            "department_id": self.department_id,
            "department_name": self.department.name if self.department else None,
            "job_role": self.job_role,
            "job_level": self.job_level,
            "date_joined": iso(self.date_joined),
            "employment_status": self.employment_status,
            "exit_date": iso(self.exit_date),
            "created_at": iso(self.created_at),
            "updated_at": iso(self.updated_at),
        }

    def __repr__(self) -> str:
        return f"<Employee {self.employee_code} {self.full_name}>"
