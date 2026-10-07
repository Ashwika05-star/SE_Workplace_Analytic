"""SystemSetting entity (D1): simple key/value configuration editable by the admin."""
from __future__ import annotations

from datetime import date
from typing import Optional

from app_core.extensions import db

from ._helpers import now


def _current_quarter(today: Optional[date] = None) -> str:
    today = today or date.today()
    return f"{today.year}-Q{(today.month - 1) // 3 + 1}"


def default_settings() -> dict:
    """Section 6 defaults. A function (not a constant) so the survey period is computed today."""
    return {
        "alpha": "0.05",
        "correction_method": "benjamini_hochberg",
        "min_sample_size": "30",
        "min_group_size": "5",
        "survey_open": "true",
        "current_survey_period": _current_quarter(),
        "organization_name": "Demo Organization",
    }


class SystemSetting(db.Model):
    __tablename__ = "system_settings"

    key = db.Column(db.String(50), primary_key=True)
    value = db.Column(db.String(255), nullable=False)
    updated_at = db.Column(db.DateTime, nullable=False, default=now, onupdate=now)
    updated_by = db.Column(db.Integer, db.ForeignKey("users.id"), nullable=True)

    @staticmethod
    def get(key: str, fallback: Optional[str] = None) -> Optional[str]:
        setting = db.session.get(SystemSetting, key)
        return setting.value if setting else fallback

    @staticmethod
    def ensure_defaults() -> int:
        """Insert any missing default settings; never overwrite existing values.

        Returns how many settings were added.
        """
        added = 0
        for key, value in default_settings().items():
            if db.session.get(SystemSetting, key) is None:
                db.session.add(SystemSetting(key=key, value=value))
                added += 1
        db.session.commit()
        return added
