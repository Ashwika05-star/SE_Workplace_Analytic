"""Report entity (D5): a record of every generated PDF."""
from app_core.extensions import db

from ._helpers import iso, now


class Report(db.Model):
    __tablename__ = "reports"
    __table_args__ = (
        db.CheckConstraint(
            "report_type IN ('hr_analysis','employee_personal')", name="ck_report_type"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    report_type = db.Column(db.String(20), nullable=False)
    analysis_result_id = db.Column(db.Integer, db.ForeignKey("analysis_results.id"), nullable=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=True)
    file_path = db.Column(db.String(500), nullable=False)
    generated_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    analysis_result = db.relationship("AnalysisResult")
    employee = db.relationship("Employee")
    generator = db.relationship("User")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "report_type": self.report_type,
            "analysis_result_id": self.analysis_result_id,
            "employee_id": self.employee_id,
            "file_name": self.file_path.replace("\\", "/").split("/")[-1],
            "generated_by": self.generated_by,
            "generator_name": self.generator.full_name if self.generator else None,
            "created_at": iso(self.created_at),
        }
