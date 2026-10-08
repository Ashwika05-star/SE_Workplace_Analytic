"""AdminController — Section 13: users, departments, settings, backup/restore, repository.

Methods take ids/values and return plain Python data (dicts/lists) or an ActionResult whose
`data` is a dict, never ORM objects or HTML, so the HTML routes and the JSON API share them.
"""
from __future__ import annotations

import re
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Optional

from flask import current_app
from sqlalchemy import func, text

from app_core.extensions import db
from models import (
    ROLE_ADMIN,
    ROLE_EMPLOYEE,
    ROLE_HR,
    AnalysisResult,
    BackupRecord,
    Department,
    Employee,
    EmployeeDataset,
    EmployeeRecord,
    SystemSetting,
    User,
)

from .result import ActionResult

# Admins create staff accounts only. Employee accounts are created by the employee
# registering with the code HR gave them, so every employee account is linked to an
# Employee record (Section 5).
CREATABLE_ROLES = (ROLE_HR, ROLE_ADMIN)

CORRECTION_METHODS = ("benjamini_hochberg", "bonferroni")
SURVEY_PERIOD_PATTERN = re.compile(r"^\d{4}-Q[1-4]$")
SQLITE_HEADER = b"SQLite format 3\x00"
NOT_FOUND = "The requested item was not found."


class AdminController:
    # ------------------------------------------------------------------ users
    def manage_users(self) -> list:
        """All user accounts, for the user management table."""
        users = db.session.scalars(db.select(User).order_by(User.role, User.username)).all()
        return [u.to_dict() for u in users]

    def get_user(self, user_id: int) -> Optional[dict]:
        user = db.session.get(User, user_id)
        return user.to_dict() if user else None

    def create_user(self, username: str, email: str, full_name: str, role: str,
                    password: str) -> ActionResult:
        username, email = username.strip(), email.strip().lower()
        if role not in CREATABLE_ROLES:
            return ActionResult(False, "Admins can create HR Manager or Administrator accounts only. "
                                       "Employees register with their employee code.")
        if db.session.scalar(db.select(User).filter_by(username=username)):
            return ActionResult(False, "That username is already taken.")
        if db.session.scalar(db.select(User).filter_by(email=email)):
            return ActionResult(False, "An account with that email already exists.")
        user = User(username=username, email=email, full_name=full_name.strip(), role=role)
        user.set_password(password)
        db.session.add(user)
        db.session.commit()
        return ActionResult(True, f"User '{username}' created.", user.to_dict())

    def update_user(self, user_id: int, full_name: str, email: str, role: str,
                    acting_admin_id: int) -> ActionResult:
        """Edit name, email and role.

        Rules (explained in the viva notes):
        - An admin cannot change their own role, so the system can never be left with
          no administrator by accident.
        - Role 'employee' belongs only to accounts linked to an Employee record, and a
          linked account stays an employee — the employee dashboard depends on that link.
        """
        user = db.session.get(User, user_id)
        if user is None:
            return ActionResult(False, NOT_FOUND)
        email = email.strip().lower()
        if role != user.role:
            if user.id == acting_admin_id:
                return ActionResult(False, "You cannot change your own role.")
            if user.employee is not None:
                return ActionResult(False, "This account is linked to an employee record, so its role must stay Employee.")
            if role == ROLE_EMPLOYEE:
                return ActionResult(False, "Only accounts linked to an employee record can have the Employee role.")
            if role not in CREATABLE_ROLES:
                return ActionResult(False, "Unknown role.")
        clash = db.session.scalar(db.select(User).filter(User.email == email, User.id != user.id))
        if clash:
            return ActionResult(False, "An account with that email already exists.")
        user.full_name, user.email, user.role = full_name.strip(), email, role
        db.session.commit()
        return ActionResult(True, f"User '{user.username}' updated.", user.to_dict())

    def set_user_active(self, user_id: int, active: bool, acting_admin_id: int) -> ActionResult:
        """Activate/deactivate instead of deleting, so history (reviews, uploads) keeps its author."""
        user = db.session.get(User, user_id)
        if user is None:
            return ActionResult(False, NOT_FOUND)
        if user.id == acting_admin_id and not active:
            return ActionResult(False, "You cannot deactivate your own account.")
        user.is_active = active
        db.session.commit()
        state = "activated" if active else "deactivated"
        return ActionResult(True, f"User '{user.username}' {state}.", user.to_dict())

    def toggle_user_active(self, user_id: int, acting_admin_id: int) -> ActionResult:
        user = db.session.get(User, user_id)
        if user is None:
            return ActionResult(False, NOT_FOUND)
        return self.set_user_active(user_id, not user.is_active, acting_admin_id)

    def reset_password(self, user_id: int, new_password: str) -> ActionResult:
        user = db.session.get(User, user_id)
        if user is None:
            return ActionResult(False, NOT_FOUND)
        user.set_password(new_password)
        db.session.commit()
        return ActionResult(True, f"Password for '{user.username}' has been reset.", user.to_dict())

    # ------------------------------------------------------------ departments
    def manage_departments(self) -> list:
        """Departments with how many employees each has (needed to know which can be deleted)."""
        rows = db.session.execute(
            db.select(Department, func.count(Employee.id))
            .outerjoin(Employee, Employee.department_id == Department.id)
            .group_by(Department.id)
            .order_by(Department.name)
        ).all()
        return [dict(dept.to_dict(), employee_count=count) for dept, count in rows]

    def get_department(self, department_id: int) -> Optional[dict]:
        dept = db.session.get(Department, department_id)
        return dept.to_dict() if dept else None

    def _name_taken(self, name: str, exclude_id: Optional[int] = None) -> bool:
        query = db.select(Department).filter(func.lower(Department.name) == name.lower())
        if exclude_id is not None:
            query = query.filter(Department.id != exclude_id)
        return db.session.scalar(query) is not None

    def create_department(self, name: str, description: Optional[str]) -> ActionResult:
        name = name.strip()
        if self._name_taken(name):
            return ActionResult(False, f"A department named '{name}' already exists.")
        dept = Department(name=name, description=(description or "").strip() or None)
        db.session.add(dept)
        db.session.commit()
        return ActionResult(True, f"Department '{name}' created.", dept.to_dict())

    def update_department(self, department_id: int, name: str, description: Optional[str]) -> ActionResult:
        dept = db.session.get(Department, department_id)
        if dept is None:
            return ActionResult(False, NOT_FOUND)
        name = name.strip()
        if self._name_taken(name, exclude_id=dept.id):
            return ActionResult(False, f"A department named '{name}' already exists.")
        dept.name, dept.description = name, (description or "").strip() or None
        db.session.commit()
        return ActionResult(True, f"Department '{name}' updated.", dept.to_dict())

    def delete_department(self, department_id: int) -> ActionResult:
        """Refuse if any employee (current or former) still belongs to the department."""
        dept = db.session.get(Department, department_id)
        if dept is None:
            return ActionResult(False, NOT_FOUND)
        count = db.session.scalar(db.select(func.count(Employee.id)).filter_by(department_id=dept.id))
        if count:
            return ActionResult(False, f"Cannot delete '{dept.name}': it has {count} employee(s). "
                                       "Move them to another department first.")
        name = dept.name
        db.session.delete(dept)
        db.session.commit()
        return ActionResult(True, f"Department '{name}' deleted.")

    # --------------------------------------------------------------- settings
    def get_settings(self) -> dict:
        SystemSetting.ensure_defaults()
        return {s.key: s.value for s in db.session.scalars(db.select(SystemSetting))}

    def configure_system(self, values: dict, acting_admin_id: int) -> ActionResult:
        """Validate every setting, then save all of them together (all-or-nothing).

        The statistics engine reads these values, so invalid ones (e.g. alpha = 2) are
        rejected here rather than causing wrong results later.
        """
        errors = []
        alpha = min_sample = min_group = None
        try:
            alpha = float(values["alpha"])
            if not 0.001 <= alpha <= 0.10:
                errors.append("Significance level (alpha) must be between 0.001 and 0.10.")
        except (KeyError, TypeError, ValueError):
            errors.append("Significance level (alpha) must be a number.")
        if values.get("correction_method") not in CORRECTION_METHODS:
            errors.append("Correction method must be Benjamini–Hochberg or Bonferroni.")
        try:
            min_sample = int(values["min_sample_size"])
            min_group = int(values["min_group_size"])
            if not 10 <= min_sample <= 10000:
                errors.append("Minimum sample size must be between 10 and 10000.")
            if not 2 <= min_group <= 1000:
                errors.append("Minimum group size must be between 2 and 1000.")
            if min_group > min_sample:
                errors.append("Minimum group size cannot be larger than the minimum sample size.")
        except (KeyError, TypeError, ValueError):
            errors.append("Minimum sample size and minimum group size must be whole numbers.")
        period = str(values.get("current_survey_period", "")).strip().upper()
        if not SURVEY_PERIOD_PATTERN.match(period):
            errors.append("Current survey period must look like 2026-Q4.")
        org = str(values.get("organization_name", "")).strip()
        if not 1 <= len(org) <= 100:
            errors.append("Organization name must be 1–100 characters.")
        if errors:
            return ActionResult(False, " ".join(errors), {"errors": errors})

        cleaned = {
            "alpha": f"{alpha:g}",
            "correction_method": values["correction_method"],
            "min_sample_size": str(min_sample),
            "min_group_size": str(min_group),
            "survey_open": "true" if values.get("survey_open") else "false",
            "current_survey_period": period,
            "organization_name": org,
        }
        for key, value in cleaned.items():
            setting = db.session.get(SystemSetting, key) or SystemSetting(key=key)
            if setting.value != value:
                setting.value = value
                setting.updated_by = acting_admin_id
            db.session.add(setting)
        db.session.commit()
        return ActionResult(True, "Settings saved.", cleaned)

    # ---------------------------------------------------------- backup/restore
    @property
    def backup_dir(self) -> Path:
        path = Path(current_app.config["BACKUP_DIR"])
        path.mkdir(parents=True, exist_ok=True)
        return path

    def list_backups(self) -> list:
        records = db.session.scalars(db.select(BackupRecord).order_by(BackupRecord.created_at.desc())).all()
        return [r.to_dict() for r in records]

    def _snapshot(self, acting_admin_id: int, note: Optional[str]) -> BackupRecord:
        """Copy the live database with SQLite's online backup API.

        Why the backup API and not a plain file copy: it copies a consistent snapshot
        page by page even while the app is using the database, so the backup is never
        half-written.
        """
        filename = f"backup_{datetime.now():%Y%m%d_%H%M%S_%f}.db"
        target_path = self.backup_dir / filename
        db.session.commit()  # make sure nothing pending is left out of the snapshot
        raw = db.engine.raw_connection()
        target = sqlite3.connect(str(target_path))
        try:
            raw.driver_connection.backup(target)
        finally:
            target.close()
            raw.close()
        record = BackupRecord(file_path=str(target_path), created_by=acting_admin_id,
                              note=(note or "").strip() or None)
        db.session.add(record)
        db.session.commit()
        return record

    def backup_database(self, acting_admin_id: int, note: Optional[str] = "") -> ActionResult:
        record = self._snapshot(acting_admin_id, note)
        return ActionResult(True, f"Backup created: {Path(record.file_path).name}", record.to_dict())

    def validate_backup_file(self, path: Path) -> ActionResult:
        """Check a file really is a complete backup of THIS application's database
        before it is allowed to replace the live data."""
        path = Path(path)
        if not path.is_file() or path.stat().st_size == 0:
            return ActionResult(False, "Backup file not found or empty.")
        with open(path, "rb") as handle:
            if handle.read(16) != SQLITE_HEADER:
                return ActionResult(False, "The file is not a SQLite database.")
        try:
            conn = sqlite3.connect(f"file:{path}?mode=ro", uri=True)  # read-only: never alter the file
            try:
                integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
                tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            finally:
                conn.close()
        except sqlite3.DatabaseError as exc:
            return ActionResult(False, f"The file could not be read as a SQLite database ({exc}).")
        if integrity != "ok":
            return ActionResult(False, f"The backup failed the integrity check: {integrity}")
        missing = sorted(set(db.metadata.tables) - tables)
        if missing:
            return ActionResult(False, "The file is not a backup of this application. Missing tables: "
                                       + ", ".join(missing))
        return ActionResult(True, "Backup file is valid.")

    def backup_file_path(self, backup_id: int) -> Optional[Path]:
        """Path of a listed backup, only if it lies inside the backups folder (else None)."""
        record = db.session.get(BackupRecord, backup_id)
        if record is None:
            return None
        path = Path(record.file_path)
        try:
            path.resolve().relative_to(self.backup_dir.resolve())
        except ValueError:
            return None
        return path

    def backup_exists(self, backup_id: int) -> bool:
        return db.session.get(BackupRecord, backup_id) is not None

    def restore_database(self, source_path: Path, acting_admin_id: int) -> ActionResult:
        """Replace the live database with a validated backup.

        Steps: 1) validate the file, 2) take an automatic safety backup of the current
        data (so a mistaken restore can itself be undone), 3) copy the backup over the
        live database with the same online backup API, in the reverse direction.
        """
        source_path = Path(source_path)
        check = self.validate_backup_file(source_path)
        if not check.success:
            return check
        safety = self._snapshot(acting_admin_id, "Automatic safety backup before restore")
        safety_path = safety.file_path
        # Remember the backup history (including the safety backup) as plain values,
        # because the restored file is older and does not know about later backups.
        history = [
            {"file_path": r.file_path, "created_by": r.created_by, "created_at": r.created_at, "note": r.note}
            for r in db.session.scalars(db.select(BackupRecord).order_by(BackupRecord.created_at.desc()))
        ]

        db.session.remove()  # release the session's connection before overwriting the data
        source = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
        raw = db.engine.raw_connection()
        try:
            source.backup(raw.driver_connection)
        finally:
            source.close()
            raw.close()

        # Put back any backup records the older file is missing, so every backup file
        # (including the one just restored and the safety backup) stays listed.
        # A record is skipped only if its creator does not exist in the restored data.
        restored_paths = set(db.session.scalars(db.select(BackupRecord.file_path)))
        for item in reversed(history):  # oldest first, so ids stay in time order
            if item["file_path"] not in restored_paths and db.session.get(User, item["created_by"]):
                db.session.add(BackupRecord(**item))
        db.session.commit()
        SystemSetting.ensure_defaults()  # an older backup may predate a newer setting
        from app_core.migrations import upgrade_schema

        upgrade_schema(db.engine)  # an older backup may predate a newer table layout
        return ActionResult(True, f"Database restored from {source_path.name}. "
                                  f"Safety backup of the previous data: {Path(safety_path).name}")

    def save_uploaded_backup(self, file_storage, safe_name: str) -> Path:
        """Store an uploaded backup file in backups/ (never overwriting) and return its path."""
        path = self.backup_dir / f"uploaded_{datetime.now():%Y%m%d_%H%M%S_%f}_{safe_name}"
        file_storage.save(str(path))
        return path

    # ------------------------------------------------------------- repository
    def repository_stats(self) -> dict:
        """Datasets, row counts for every table, and SQLite's own integrity check."""
        datasets = db.session.scalars(
            db.select(EmployeeDataset).order_by(EmployeeDataset.uploaded_at.desc())
        ).all()
        table_counts = {
            table.name: db.session.scalar(db.select(func.count()).select_from(table))
            for table in db.metadata.sorted_tables
        }
        integrity = db.session.execute(text("PRAGMA integrity_check")).scalars().all()
        return {
            "datasets": [d.to_dict() for d in datasets],
            "table_counts": table_counts,
            "integrity": integrity,
            "integrity_ok": integrity == ["ok"],
        }

    def dashboard_summary(self) -> dict:
        """Live counts for the admin dashboard cards."""
        last_backup = db.session.scalar(db.select(BackupRecord).order_by(BackupRecord.created_at.desc()))
        return {
            "users_total": db.session.scalar(db.select(func.count(User.id))),
            "users_active": db.session.scalar(db.select(func.count(User.id)).filter(User.is_active.is_(True))),
            "departments": db.session.scalar(db.select(func.count(Department.id))),
            "datasets": db.session.scalar(db.select(func.count(EmployeeDataset.id))),
            "last_backup": last_backup.to_dict() if last_backup else None,
        }

    def archive_dataset(self, dataset_id: int) -> ActionResult:
        """Archiving hides a dataset from use but keeps it (and its analyses) for the record."""
        dataset = db.session.get(EmployeeDataset, dataset_id)
        if dataset is None:
            return ActionResult(False, NOT_FOUND)
        if dataset.status == "archived":
            return ActionResult(False, f"Dataset '{dataset.name}' is already archived.")
        dataset.status, dataset.is_active = "archived", False
        db.session.commit()
        return ActionResult(True, f"Dataset '{dataset.name}' archived.", dataset.to_dict())

    def delete_dataset(self, dataset_id: int) -> ActionResult:
        """Delete a dataset, its records (ON DELETE CASCADE) and its raw upload.

        Refused when saved analyses use it: deleting would break those results and
        their reports, so the admin should archive it instead.
        """
        dataset = db.session.get(EmployeeDataset, dataset_id)
        if dataset is None:
            return ActionResult(False, NOT_FOUND)
        used = db.session.scalar(db.select(func.count(AnalysisResult.id)).filter_by(dataset_id=dataset.id))
        if used:
            return ActionResult(False, f"Cannot delete '{dataset.name}': {used} saved analysis result(s) "
                                       "use it. Archive it instead.")
        record_count = db.session.scalar(db.select(func.count(EmployeeRecord.id)).filter_by(dataset_id=dataset.id))
        name, stored = dataset.name, Path(dataset.stored_path)
        db.session.delete(dataset)
        db.session.commit()
        upload_dir = Path(current_app.config["UPLOAD_DIR"]).resolve()
        if stored.is_file() and upload_dir in stored.resolve().parents:
            stored.unlink()
        return ActionResult(True, f"Dataset '{name}' deleted ({record_count} records removed).")
