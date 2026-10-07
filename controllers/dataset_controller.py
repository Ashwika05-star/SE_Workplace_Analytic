"""DatasetController — sequence diagram 3 (corrected), CLAUDE.md Section 7.

upload -> validate -> show summary -> (fatal? reject) -> HR selects cleaning options ->
clean (preview + log) -> HR confirms -> store -> optionally set active.

The raw upload is never modified. Cleaning is re-applied from the raw file at store time
using the logged options, so what is stored is exactly what the HR Manager confirmed.
"""
from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Optional

from flask import current_app
from werkzeug.utils import secure_filename

from app_core.extensions import db
from models import EmployeeDataset, EmployeeRecord
from utils.dataset_validation import (
    CLEANING_OPTIONS,
    clean_dataframe,
    read_csv,
    to_records,
    validate_dataframe,
)

from .result import ActionResult

NOT_FOUND = "Dataset not found."


class DatasetController:
    # --------------------------------------------------------------- queries
    def list_datasets(self) -> list:
        datasets = db.session.scalars(db.select(EmployeeDataset).order_by(EmployeeDataset.uploaded_at.desc())).all()
        return [d.to_dict() for d in datasets]

    def get_dataset(self, dataset_id: int) -> Optional[dict]:
        dataset = db.session.get(EmployeeDataset, dataset_id)
        return dataset.to_dict(include_reports=True) if dataset else None

    def active_dataset(self) -> Optional[dict]:
        dataset = db.session.scalar(db.select(EmployeeDataset).filter_by(is_active=True))
        return dataset.to_dict() if dataset else None

    @staticmethod
    def cleaning_options() -> dict:
        return dict(CLEANING_OPTIONS)

    # ---------------------------------------------------------------- upload
    def upload_dataset(self, file_storage, name: str, uploaded_by: int) -> ActionResult:
        """Save the raw file unchanged, create the dataset row, then validate it."""
        original = file_storage.filename or ""
        safe = secure_filename(original)
        if not safe.lower().endswith(".csv"):
            return ActionResult(False, "Only .csv files can be uploaded.")
        upload_dir = Path(current_app.config["UPLOAD_DIR"])
        upload_dir.mkdir(parents=True, exist_ok=True)
        stored = upload_dir / f"{datetime.now():%Y%m%d_%H%M%S_%f}_{safe}"
        file_storage.save(str(stored))

        dataset = EmployeeDataset(name=(name or "").strip() or Path(safe).stem, original_filename=original,
                                  stored_path=str(stored), uploaded_by=uploaded_by, status="uploaded")
        db.session.add(dataset)
        db.session.commit()
        validation = self.validate_dataset(dataset.id)
        message = ("File uploaded and validated." if validation.success
                   else "File uploaded but rejected: " + validation.message)
        return ActionResult(validation.success, message, self.get_dataset(dataset.id))

    # -------------------------------------------------------------- validate
    def validate_dataset(self, dataset_id: int) -> ActionResult:
        """Read-only checks. Status becomes 'validated' unless a fatal error was found,
        in which case it stays 'uploaded' and the HR Manager must upload a corrected file."""
        dataset = db.session.get(EmployeeDataset, dataset_id)
        if dataset is None:
            return ActionResult(False, NOT_FOUND)
        df, error = read_csv(Path(dataset.stored_path))
        report = validate_dataframe(df, error)
        dataset.validation_report = report
        dataset.raw_row_count = report["row_count"]
        if not report["fatal"]:
            dataset.status = "validated"
        db.session.commit()
        if report["fatal"]:
            return ActionResult(False, " ".join(report["fatal_errors"]) + " Please upload a corrected file.",
                                {"validation_report": report})
        return ActionResult(True, "Validation complete.", {"validation_report": report})

    # ----------------------------------------------------------------- clean
    def _apply_options(self, dataset: EmployeeDataset, options: list):
        df, error = read_csv(Path(dataset.stored_path))
        if df is None:
            raise ValueError(error)
        cleaned, log = clean_dataframe(df, options)
        log["remaining_problems"] = validate_dataframe(cleaned)["blocking_problems"] if len(cleaned) else ["no_rows"]
        log["storable"] = not log["remaining_problems"]
        return cleaned, log

    def clean_dataset(self, dataset_id: int, options: list) -> ActionResult:
        """Preview the selected cleaning: compute and save the cleaning log. Nothing is
        stored in employee_records until the HR Manager confirms with store_dataset."""
        dataset = db.session.get(EmployeeDataset, dataset_id)
        if dataset is None:
            return ActionResult(False, NOT_FOUND)
        if dataset.status not in ("validated",):
            return ActionResult(False, "Only a validated dataset that has not been stored yet can be cleaned.")
        unknown = [o for o in options if o not in CLEANING_OPTIONS]
        if unknown:
            return ActionResult(False, f"Unknown cleaning option(s): {', '.join(unknown)}")
        _, log = self._apply_options(dataset, options)
        log["previewed_at"] = datetime.now().isoformat(timespec="seconds")
        dataset.cleaning_log = log
        dataset.clean_row_count = log["rows_after"]
        db.session.commit()
        if log["storable"]:
            return ActionResult(True, f"Cleaning preview ready: {log['rows_after']} of {log['rows_before']} rows "
                                      "would be stored. Review the log, then confirm.", {"cleaning_log": log})
        return ActionResult(False, "Problems remain after cleaning ("
                                   + ", ".join(log["remaining_problems"]).replace("_", " ")
                                   + "). Select further options; nothing has been stored.", {"cleaning_log": log})

    # ----------------------------------------------------------------- store
    def store_dataset(self, dataset_id: int) -> ActionResult:
        """Write the confirmed, cleaned rows to employee_records in ONE transaction:
        either every row is stored or none is."""
        dataset = db.session.get(EmployeeDataset, dataset_id)
        if dataset is None:
            return ActionResult(False, NOT_FOUND)
        if dataset.status != "validated" or not dataset.cleaning_log:
            return ActionResult(False, "Preview the cleaning first, then confirm to store.")
        cleaned, log = self._apply_options(dataset, dataset.cleaning_log["options_selected"])
        if not log["storable"]:
            return ActionResult(False, "This dataset still has problems and cannot be stored.")
        try:
            db.session.add_all(EmployeeRecord(dataset_id=dataset.id, **rec) for rec in to_records(cleaned))
            dataset.status = "cleaned"
            dataset.clean_row_count = len(cleaned)
            log["stored_at"] = datetime.now().isoformat(timespec="seconds")
            log["previewed_at"] = dataset.cleaning_log.get("previewed_at")
            dataset.cleaning_log = log
            db.session.commit()
        except Exception:
            db.session.rollback()
            raise
        return ActionResult(True, f"{len(cleaned)} records stored.", self.get_dataset(dataset.id))

    # ------------------------------------------------------------ set active
    def set_active_dataset(self, dataset_id: int) -> ActionResult:
        """Make this the dataset used by dashboards and historical analyses. Only one dataset
        is active at a time (also enforced by a partial unique index in the database)."""
        dataset = db.session.get(EmployeeDataset, dataset_id)
        if dataset is None:
            return ActionResult(False, NOT_FOUND)
        if dataset.status != "cleaned":
            return ActionResult(False, "Only a stored (cleaned) dataset can be made active.")
        for other in db.session.scalars(db.select(EmployeeDataset).filter_by(is_active=True)):
            other.is_active = False
        db.session.flush()  # clear the old flag before setting the new one (unique index)
        dataset.is_active = True
        db.session.commit()
        return ActionResult(True, f"'{dataset.name}' is now the active dataset.", dataset.to_dict())
