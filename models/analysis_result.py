"""AnalysisResult entity (D4): every saved analysis run, with the data source it used."""
from app_core.extensions import db

from ._helpers import now


class AnalysisResult(db.Model):
    __tablename__ = "analysis_results"
    __table_args__ = (
        db.CheckConstraint(
            "analysis_type IN ('wellbeing','performance','attrition','correlation','department')",
            name="ck_analysis_type",
        ),
        # Rule 5: the two data sources are never merged — each result records exactly one.
        db.CheckConstraint(
            "data_source IN ('historical','survey')", name="ck_analysis_data_source"
        ),
    )

    id = db.Column(db.Integer, primary_key=True)
    analysis_type = db.Column(db.String(20), nullable=False)
    data_source = db.Column(db.String(20), nullable=False)
    dataset_id = db.Column(db.Integer, db.ForeignKey("employee_datasets.id"), nullable=True)
    parameters = db.Column(db.JSON)
    results = db.Column(db.JSON)
    insights = db.Column(db.JSON)
    sample_size = db.Column(db.Integer)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    dataset = db.relationship("EmployeeDataset")
    creator = db.relationship("User")
