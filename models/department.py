"""Department entity (D1) — live organization departments, not IBM dataset departments."""
from app_core.extensions import db

from ._helpers import iso, now


class Department(db.Model):
    __tablename__ = "departments"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), unique=True, nullable=False)
    description = db.Column(db.String(255))
    created_at = db.Column(db.DateTime, nullable=False, default=now)

    employees = db.relationship("Employee", back_populates="department")

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "description": self.description,
                "created_at": iso(self.created_at)}

    def __repr__(self) -> str:
        return f"<Department {self.name}>"
