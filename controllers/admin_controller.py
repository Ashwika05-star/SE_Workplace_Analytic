"""AdminController — Section 13: users, departments, settings, backup/restore, repository.

Every method returns plain data or an ActionResult; routes only display the outcome.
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


class AdminController:
    # ------------------------------------------------------------------ users
    def manage_users(self) -> list:
        """All user accounts, for the user management table."""
        return db.session.scalars(db.select(User).order_by(User.role, User.username)).all()

    def get_user(self, user_id: int) -> Optional[User]:
        return db.session.get(User, user_id)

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
        return ActionResult(True, f"User '{username}' created.", user)

    def update_user(self, user: User, full_name: str, email: str, role: str,
                    acting_admin: User) -> ActionResult:
        """Edit name, email and role.

        Rules (explained in the viva notes):
        - An admin cannot change their own role, so the system can never be left with
          no administrator by accident.
        - Role 'employee' belongs only to accounts linked to an Employee record, and a
          linked account stays an employee — the employee dashboard depends on that link.
        """
        email = email.strip().lower()
        if role != user.role:
            if user.id == acting_admin.id:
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
        return ActionResult(True, f"User '{user.username}' updated.", user)

    def set_user_active(self, user: User, active: bool, acting_admin: User) -> ActionResult:
        """Activate/deactivate instead of deleting, so history (reviews, uploads) keeps its author."""
        if user.id == acting_admin.id and not active:
            return ActionResult(False, "You cannot deactivate your own account.")
        user.is_active = active
        db.session.commit()
        state = "activated" if active else "deactivated"
        return ActionResult(True, f"User '{user.username}' {state}.", user)

    def reset_password(self, user: User, new_password: str) -> ActionResult:
        user.set_password(new_password)
        db.session.commit()
        return ActionResult(True, f"Password for '{user.username}' has been reset.", user)

    # ------------------------------------------------------------ departments
    def manage_departments(self) -> list:
        """Departments with how many employees each has (needed to know which can be deleted)."""
        rows = db.session.execute(
            db.select(Department, func.count(Employee.id))
            .outerjoin(Employee, Employee.department_id == Department.id)
            .group_by(Department.id)
            .order_by(Department.name)
        ).all()
        return [{"department": dept, "employee_count": count} for dept, count in rows]

    def get_department(self, department_id: int) -> Optional[Department]:
        return db.session.get(Department, department_id)

    def _name_taken(self, name: str, exclude_id: Optional[int] = None) -> bool:
        query = db.select(Department).filter(func.lower(Department.name) == name.lower())
        if exclude_id is not None:
            query = query.filter(Department.id != exclude_id)
        return db.session.scalar(query) is not None

    def create_department(self, name: str, description: str) -> ActionResult:
        name = name.strip()
        if self._name_taken(name):
            return ActionResult(False, f"A department named '{name}' already exists.")
        dept = Department(name=name, description=(description or "").strip() or None)
        db.session.add(dept)
        db.session.commit()
        return ActionResult(True, f"Department '{name}' created.", dept)

    def update_department(self, dept: Department, name: str, description: str) -> ActionResult:
        name = name.strip()
        if self._name_taken(name, exclude_id=dept.id):
            return ActionResult(False, f"A department named '{name}' already exists.")
        dept.name, dept.description = name, (description or "").strip() or None
        db.session.commit()
        return ActionResult(True, f"Department '{name}' updated.", dept)

    def delete_department(self, dept: Department) -> ActionResult:
        """Refuse if any employee (current or former) still belongs to the department."""
        count = db.session.scalar(db.select(func.count(Employee.id)).filter_by(department_id=dept.id))
        if count:
            return ActionResult(False, f"Cannot delete '{dept.name}': it has {count} employee(s). "
                                       "Move them to another department first.")
        db.session.delete(dept)
        db.session.commit()
        return ActionResult(True, f"Department '{dept.name}' deleted.")

    # --------------------------------------------------------------- settings
    def get_settings(self) -> dict:
        SystemSetting.ensure_defaults()
        return {s.key: s.value for s in db.session.scalars(db.select(SystemSetting))}

    def configure_system(self, values: dict, acting_admin: User) -> ActionResult:
        """Validate every setting, then save all of them together (all-or-nothing).

        The statistics engine reads these values, so invalid ones (e.g. alpha = 2) are
        rejected here rather than causing wrong results later.
        """
        errors = []
        try:
            alpha = float(values["alpha"])
            if not 0.001 <= alpha <= 0.10:
                errors.append("Significance level (alpha) must be between 0.001 and 0.10.")
        except (TypeError, ValueError):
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
        except (TypeError, ValueError):
            errors.append("Minimum sample size and minimum group size must be whole numbers.")
        period = str(values.get("current_survey_period", "")).strip().upper()
        if not SURVEY_PERIOD_PATTERN.match(period):
            errors.append("Current survey period must look like 2026-Q4.")
        org = str(values.get("organization_name", "")).strip()
        if not 1 <= len(org) <= 100:
            errors.append("Organization name must be 1–100 characters.")
        if errors:
            return ActionResult(False, " ".join(errors), errors)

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
                setting.updated_by = acting_admin.id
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
        return db.session.scalars(db.select(BackupRecord).order_by(BackupRecord.created_at.desc())).all()

    def backup_database(self, acting_admin: User, note: str = "") -> ActionResult:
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
        record = BackupRecord(file_path=str(target_path), created_by=acting_admin.id,
                              note=(note or "").strip() or None)
        db.session.add(record)
        db.session.commit()
        return ActionResult(True, f"Backup created: {filename}", record)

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

    def get_backup(self, backup_id: int) -> Optional[BackupRecord]:
        return db.session.get(BackupRecord, backup_id)

    def backup_path_is_safe(self, record: BackupRecord) -> bool:
        """Only restore files that live inside the backups folder."""
        try:
            Path(record.file_path).resolve().relative_to(self.backup_dir.resolve())
            return True
        except ValueError:
            return False

    def restore_database(self, source_path: Path, acting_admin: User) -> ActionResult:
        """Replace the live database with a validated backup.

        Steps: 1) validate the file, 2) take an automatic safety backup of the current
        data (so a mistaken restore can itself be undone), 3) copy the backup over the
        live database with the same online backup API, in the reverse direction.
        """
        source_path = Path(source_path)
        check = self.validate_backup_file(source_path)
        if not check.success:
            return check
        safety = self.backup_database(acting_admin, note="Automatic safety backup before restore")
        safety_path = safety.data.file_path
        # Remember the backup history (including the safety backup) as plain values,
        # because the restored file is older and does not know about later backups.
        history = [
            {"file_path": r.file_path, "created_by": r.created_by, "created_at": r.created_at, "note": r.note}
            for r in self.list_backups()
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
            "datasets": datasets,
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
            "last_backup": last_backup,
        }

    def get_dataset(self, dataset_id: int) -> Optional[EmployeeDataset]:
        return db.session.get(EmployeeDataset, dataset_id)

    def archive_dataset(self, dataset: EmployeeDataset) -> ActionResult:
        """Archiving hides a dataset from use but keeps it (and its analyses) for the record."""
        if dataset.status == "archived":
            return ActionResult(False, f"Dataset '{dataset.name}' is already archived.")
        dataset.status, dataset.is_active = "archived", False
        db.session.commit()
        return ActionResult(True, f"Dataset '{dataset.name}' archived.")

    def delete_dataset(self, dataset: EmployeeDataset) -> ActionResult:
        """Delete a dataset, its records (ON DELETE CASCADE) and its raw upload.

        Refused when saved analyses use it: deleting would break those results and
        their reports, so the admin should archive it instead.
        """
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
