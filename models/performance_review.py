"""PerformanceReview entity (D2)."""
from app_core.extensions import db

from ._helpers import iso, now


class PerformanceReview(db.Model):
    __tablename__ = "performance_reviews"
    __table_args__ = (
        db.UniqueConstraint("employee_id", "review_period", name="uq_review_employee_period"),
        db.CheckConstraint("rating BETWEEN 1 AND 4", name="ck_review_rating"),
    )

    id = db.Column(db.Integer, primary_key=True)
    employee_id = db.Column(db.Integer, db.ForeignKey("employees.id"), nullable=False)
    review_period = db.Column(db.String(10), nullable=False)
    rating = db.Column(db.Integer, nullable=False)
    comments = db.Column(db.Text)
    reviewed_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    employee = db.relationship("Employee", back_populates="performance_reviews")
    reviewer = db.relationship("User")

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "employee_id": self.employee_id,
            "review_period": self.review_period,
            "rating": self.rating,
            "comments": self.comments,
            "reviewed_by": self.reviewed_by,
            "reviewer_name": self.reviewer.full_name if self.reviewer else None,
            "created_at": iso(self.created_at),
        }
