"""Historical dataset entities (D3): uploaded IBM CSV files and their cleaned rows."""
from sqlalchemy import text

from app_core.extensions import db

from ._helpers import iso, now

# 1–4 scale columns get a CHECK constraint so invalid values can never be stored.
ONE_TO_FOUR_COLUMNS = (
    "environment_satisfaction",
    "job_involvement",
    "job_satisfaction",
    "performance_rating",
    "relationship_satisfaction",
    "work_life_balance",
)


class EmployeeDataset(db.Model):
    __tablename__ = "employee_datasets"
    __table_args__ = (
        db.CheckConstraint(
            "status IN ('uploaded','validated','cleaned','archived')",
            name="ck_dataset_status",
        ),
        # Partial unique index: at most ONE row may have is_active = 1.
        # The database itself enforces "only one active dataset".
        db.Index(
            "uq_one_active_dataset",
            "is_active",
            unique=True,
            sqlite_where=text("is_active = 1"),
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(120), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_path = db.Column(db.String(500), nullable=False)
    uploaded_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    uploaded_at = db.Column(db.DateTime, nullable=False, default=now)
    status = db.Column(db.String(20), nullable=False, default="uploaded")
    is_active = db.Column(db.Boolean, nullable=False, default=False)
    raw_row_count = db.Column(db.Integer)
    clean_row_count = db.Column(db.Integer)
    validation_report = db.Column(db.JSON)
    cleaning_log = db.Column(db.JSON)

    records = db.relationship(
        "EmployeeRecord",
        back_populates="dataset",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )
    uploader = db.relationship("User")

    def to_dict(self, include_reports: bool = False) -> dict:
        data = {
            "id": self.id,
            "name": self.name,
            "original_filename": self.original_filename,
            "uploaded_by": self.uploaded_by,
            "uploader_username": self.uploader.username if self.uploader else None,
            "uploaded_at": iso(self.uploaded_at),
            "status": self.status,
            "is_active": self.is_active,
            "raw_row_count": self.raw_row_count,
            "clean_row_count": self.clean_row_count,
        }
        if include_reports:
            data["validation_report"] = self.validation_report
            data["cleaning_log"] = self.cleaning_log
        return data


class EmployeeRecord(db.Model):
    """One cleaned row of the IBM HR dataset (synthetic benchmark data)."""

    __tablename__ = "employee_records"
    __table_args__ = (
        db.UniqueConstraint("dataset_id", "employee_number", name="uq_record_dataset_empnum"),
        *(
            db.CheckConstraint(f"{col} BETWEEN 1 AND 4", name=f"ck_record_{col}")
            for col in ONE_TO_FOUR_COLUMNS
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    dataset_id = db.Column(
        db.Integer, db.ForeignKey("employee_datasets.id", ondelete="CASCADE"), nullable=False
    )
    employee_number = db.Column(db.Integer, nullable=False)
    age = db.Column(db.Integer)
    attrition = db.Column(db.Boolean)
    business_travel = db.Column(db.String(30))
    # Plain text on purpose (NOT a foreign key): IBM departments are part of the
    # historical benchmark data and are unrelated to the live `departments` table.
    department_name = db.Column(db.String(100))
    distance_from_home = db.Column(db.Integer)
    education = db.Column(db.Integer)
    education_field = db.Column(db.String(50))
    environment_satisfaction = db.Column(db.Integer)
    gender = db.Column(db.String(10))
    job_involvement = db.Column(db.Integer)
    job_level = db.Column(db.Integer)
    job_role = db.Column(db.String(50))
    job_satisfaction = db.Column(db.Integer)
    marital_status = db.Column(db.String(20))
    monthly_income = db.Column(db.Integer)
    num_companies_worked = db.Column(db.Integer)
    overtime = db.Column(db.Boolean)
    percent_salary_hike = db.Column(db.Integer)
    performance_rating = db.Column(db.Integer)
    relationship_satisfaction = db.Column(db.Integer)
    stock_option_level = db.Column(db.Integer)
    total_working_years = db.Column(db.Integer)
    training_times_last_year = db.Column(db.Integer)
    work_life_balance = db.Column(db.Integer)
    years_at_company = db.Column(db.Integer)
    years_in_current_role = db.Column(db.Integer)
    years_since_last_promotion = db.Column(db.Integer)
    years_with_curr_manager = db.Column(db.Integer)

    dataset = db.relationship("EmployeeDataset", back_populates="records")
