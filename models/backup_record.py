"""BackupRecord entity: a log of database backups made by the admin."""
from app_core.extensions import db

from ._helpers import now


class BackupRecord(db.Model):
    __tablename__ = "backup_records"

    id = db.Column(db.Integer, primary_key=True)
    file_path = db.Column(db.String(500), nullable=False)
    created_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=False)
    created_at = db.Column(db.DateTime, nullable=False, default=now)
    note = db.Column(db.String(255))

    creator = db.relationship("User")
