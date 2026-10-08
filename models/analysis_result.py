"""AnalysisResult entity (D4): every saved analysis run, with the data source it used."""
from app_core.extensions import db

from ._helpers import iso, now


class AnalysisResult(db.Model):
    __tablename__ = "analysis_results"
    __table_args__ = (
        db.CheckConstraint(
            "analysis_type IN ('wellbeing','performance','attrition','correlation','department','question')",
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
    # SHA-256 of every input that determines the result (Phase 11 reproducibility certificate).
    fingerprint = db.Column(db.String(64), nullable=True)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    dataset = db.relationship("EmployeeDataset")
    creator = db.relationship("User")

    def to_dict(self, include_results: bool = True) -> dict:
        data = {
            "id": self.id,
            "analysis_type": self.analysis_type,
            "data_source": self.data_source,
            "dataset_id": self.dataset_id,
            "dataset_name": self.dataset.name if self.dataset else None,
            "parameters": self.parameters,
            "sample_size": self.sample_size,
            "fingerprint": self.fingerprint,
            "fingerprint_short": self.fingerprint[:12] if self.fingerprint else None,
            "created_by": self.created_by,
            "creator_name": self.creator.full_name if self.creator else None,
            "created_at": iso(self.created_at),
        }
        if include_results:
            data["results"] = self.results
            data["insights"] = self.insights
        return data
