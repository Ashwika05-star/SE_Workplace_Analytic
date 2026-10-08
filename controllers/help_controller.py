"""HelpController — Methodology & Help page (Phase 11). Returns plain data; every number
(dataset size, settings) is read from the database at request time."""
from __future__ import annotations

from analysis.glossary import TEST_EXPLANATIONS, glossary_entries
from app_core.extensions import db
from models import ROLE_HR, EmployeeDataset, EmployeeRecord, WellBeingSurvey

from .analysis_controller import analysis_settings


class HelpController:
    def view_methodology(self, role: str) -> dict:
        """HR gets the full version (statistical tests, correction, reproducibility);
        employees and admins get the overview, data-source separation, privacy and the glossary."""
        dataset = db.session.scalar(db.select(EmployeeDataset).filter_by(is_active=True))
        rows = (db.session.scalar(db.select(db.func.count(EmployeeRecord.id)).filter_by(dataset_id=dataset.id))
                if dataset else 0)
        periods = sorted(db.session.scalars(db.select(WellBeingSurvey.survey_period).distinct()), reverse=True)
        responses = db.session.scalar(db.select(db.func.count(WellBeingSurvey.id)))
        return {
            "full": role == ROLE_HR,
            "dataset": {"name": dataset.name if dataset else None, "rows": rows},
            "survey": {"periods": periods, "responses": responses},
            "settings": analysis_settings(),
            "tests": [{"name": name, "glossary_id": gid, "when": when, "effect_size_id": eid}
                      for name, gid, when, eid in TEST_EXPLANATIONS],
            "glossary": glossary_entries(),
        }
