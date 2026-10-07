"""Admin module (Section 13): users, departments, settings, backup/restore, repository."""
import io
import sqlite3
from pathlib import Path

import pytest

from app_core.extensions import db
from models import (
    AnalysisResult,
    BackupRecord,
    Department,
    EmployeeDataset,
    EmployeeRecord,
    SystemSetting,
    User,
)
from tests.conftest import login

ADMIN_GET_URLS = [
    "/admin/dashboard", "/admin/users", "/admin/users/new", "/admin/users/1/edit",
    "/admin/users/1/reset-password", "/admin/departments", "/admin/departments/new",
    "/admin/departments/1/edit", "/admin/settings", "/admin/backups", "/admin/repository",
]
ADMIN_POST_URLS = [
    "/admin/users/1/toggle-active", "/admin/departments/1/delete", "/admin/backups",
    "/admin/backups/1/restore", "/admin/backups/restore-upload",
    "/admin/repository/datasets/1/archive", "/admin/repository/datasets/1/delete",
]


def _user(username):
    return db.session.scalar(db.select(User).filter_by(username=username))


def _dept(name):
    return db.session.scalar(db.select(Department).filter_by(name=name))


@pytest.fixture()
def admin_client(client):
    login(client, "admin")
    return client


# ------------------------------------------------------------ access control
@pytest.mark.parametrize("role", ["hr", "employee"])
@pytest.mark.parametrize("url", ADMIN_GET_URLS)
def test_admin_pages_forbidden_for_other_roles(client, role, url):
    login(client, role)
    assert client.get(url).status_code == 403


@pytest.mark.parametrize("role", ["hr", "employee"])
@pytest.mark.parametrize("url", ADMIN_POST_URLS)
def test_admin_actions_forbidden_for_other_roles(client, role, url):
    login(client, role)
    assert client.post(url).status_code == 403


@pytest.mark.parametrize("url", ADMIN_GET_URLS)
def test_admin_pages_load_for_admin(admin_client, url):
    assert admin_client.get(url).status_code == 200


def test_admin_cannot_open_hr_pages(admin_client):
    assert admin_client.get("/hr/dashboard").status_code == 403


def test_dashboard_counts_come_from_database(app, admin_client):
    page = admin_client.get("/admin/dashboard").data.decode()
    with app.app_context():
        total = db.session.scalar(db.select(db.func.count(User.id)))
        active = db.session.scalar(db.select(db.func.count(User.id)).filter(User.is_active.is_(True)))
    assert f"{active} / {total}" in page  # 3 / 4 with the fixture (one inactive user)
    assert "No backups yet" in page


# ------------------------------------------------------------------- users
def _create_user(client, **overrides):
    data = {"username": "hr2", "full_name": "Second HR", "email": "hr2@example.com", "role": "hr",
            "password": "Secret@123", "confirm_password": "Secret@123"}
    data.update(overrides)
    return client.post("/admin/users/new", data=data, follow_redirects=True)


def test_create_hr_user_can_log_in(app, admin_client):
    assert b"User &#39;hr2&#39; created." in _create_user(admin_client).data
    with app.app_context():
        user = _user("hr2")
        assert user.role == "hr" and user.is_active
        assert user.password_hash != "Secret@123"
    admin_client.post("/logout")
    assert login(admin_client, "hr2", "Secret@123").headers["Location"].endswith("/hr/dashboard")


def test_create_user_duplicate_username_and_email_rejected(app, admin_client):
    assert b"username is already taken" in _create_user(admin_client, username="admin").data
    assert b"email already exists" in _create_user(admin_client, email="HR@example.com").data


def test_admin_cannot_create_employee_accounts(app, admin_client):
    _create_user(admin_client, role="employee")
    with app.app_context():
        assert _user("hr2") is None  # "employee" is not a valid choice in the form


def test_edit_user_role_hr_to_admin(app, admin_client):
    with app.app_context():
        hr_id = _user("hr").id
    response = admin_client.post(f"/admin/users/{hr_id}/edit", data={
        "full_name": "HR Manager", "email": "hr@example.com", "role": "admin"}, follow_redirects=True)
    assert b"updated" in response.data
    with app.app_context():
        assert _user("hr").role == "admin"


def test_admin_cannot_change_own_role(app, admin_client):
    with app.app_context():
        admin_id = _user("admin").id
    response = admin_client.post(f"/admin/users/{admin_id}/edit", data={
        "full_name": "System Administrator", "email": "admin@example.com", "role": "hr"}, follow_redirects=True)
    assert b"cannot change your own role" in response.data
    with app.app_context():
        assert _user("admin").role == "admin"


def test_linked_employee_role_cannot_change(app, admin_client):
    with app.app_context():
        emp_id = _user("employee").id
    response = admin_client.post(f"/admin/users/{emp_id}/edit", data={
        "full_name": "Demo Employee 01", "email": "employee@example.com", "role": "hr"}, follow_redirects=True)
    assert b"role must stay Employee" in response.data
    with app.app_context():
        assert _user("employee").role == "employee"


def test_unlinked_user_cannot_become_employee(app, admin_client):
    with app.app_context():
        hr_id = _user("hr").id
    response = admin_client.post(f"/admin/users/{hr_id}/edit", data={
        "full_name": "HR Manager", "email": "hr@example.com", "role": "employee"}, follow_redirects=True)
    assert b"Only accounts linked to an employee record" in response.data


def test_edit_user_duplicate_email_rejected(app, admin_client):
    with app.app_context():
        hr_id = _user("hr").id
    response = admin_client.post(f"/admin/users/{hr_id}/edit", data={
        "full_name": "HR Manager", "email": "admin@example.com", "role": "hr"}, follow_redirects=True)
    assert b"email already exists" in response.data


def test_deactivate_blocks_login_and_reactivate_restores_it(app, client):
    with app.app_context():
        hr_id = _user("hr").id
    login(client, "admin")
    assert b"deactivated" in client.post(f"/admin/users/{hr_id}/toggle-active", follow_redirects=True).data
    client.post("/logout")
    assert b"deactivated" in login(client, "hr", follow_redirects=True).data

    login(client, "admin")
    assert b"activated" in client.post(f"/admin/users/{hr_id}/toggle-active", follow_redirects=True).data
    client.post("/logout")
    assert login(client, "hr").headers["Location"].endswith("/hr/dashboard")


def test_admin_cannot_deactivate_self(app, admin_client):
    with app.app_context():
        admin_id = _user("admin").id
    response = admin_client.post(f"/admin/users/{admin_id}/toggle-active", follow_redirects=True)
    assert b"cannot deactivate your own account" in response.data
    with app.app_context():
        assert _user("admin").is_active


def test_reset_password(app, client):
    with app.app_context():
        hr_id = _user("hr").id
    login(client, "admin")
    response = client.post(f"/admin/users/{hr_id}/reset-password", data={
        "password": "NewPass@456", "confirm_password": "NewPass@456"}, follow_redirects=True)
    assert b"has been reset" in response.data
    client.post("/logout")
    assert b"Invalid username or password" in login(client, "hr", follow_redirects=True).data
    assert login(client, "hr", "NewPass@456").status_code == 302


def test_unknown_user_returns_404(admin_client):
    assert admin_client.get("/admin/users/9999/edit").status_code == 404


# ------------------------------------------------------------- departments
def test_create_department(app, admin_client):
    response = admin_client.post("/admin/departments/new", data={"name": "Finance", "description": "Money"},
                                 follow_redirects=True)
    assert b"Department &#39;Finance&#39; created." in response.data
    with app.app_context():
        assert _dept("Finance").description == "Money"


def test_duplicate_department_name_rejected_case_insensitive(app, admin_client):
    response = admin_client.post("/admin/departments/new", data={"name": "sales"}, follow_redirects=True)
    assert b"already exists" in response.data


def test_edit_department(app, admin_client):
    with app.app_context():
        dept_id = _dept("Operations").id
    admin_client.post(f"/admin/departments/{dept_id}/edit", data={"name": "Ops", "description": ""})
    with app.app_context():
        assert db.session.get(Department, dept_id).name == "Ops"


def test_delete_empty_department(app, admin_client):
    with app.app_context():
        dept_id = _dept("Operations").id  # no employees in the fixture
    assert b"deleted" in admin_client.post(f"/admin/departments/{dept_id}/delete", follow_redirects=True).data
    with app.app_context():
        assert db.session.get(Department, dept_id) is None


def test_cannot_delete_department_with_employees(app, admin_client):
    with app.app_context():
        dept_id = _dept("Sales").id  # EMP-0002 and EMP-0003 belong to Sales
    response = admin_client.post(f"/admin/departments/{dept_id}/delete", follow_redirects=True)
    assert b"Cannot delete" in response.data and b"2 employee(s)" in response.data
    with app.app_context():
        assert db.session.get(Department, dept_id) is not None


# ---------------------------------------------------------------- settings
VALID_SETTINGS = {
    "alpha": "0.01", "correction_method": "bonferroni", "min_sample_size": "50",
    "min_group_size": "10", "current_survey_period": "2027-q1", "organization_name": "Acme Ltd",
}  # survey_open omitted = unchecked checkbox = False


def test_settings_saved(app, admin_client):
    response = admin_client.post("/admin/settings", data=VALID_SETTINGS, follow_redirects=True)
    assert b"Settings saved." in response.data
    with app.app_context():
        assert SystemSetting.get("alpha") == "0.01"
        assert SystemSetting.get("correction_method") == "bonferroni"
        assert SystemSetting.get("min_sample_size") == "50"
        assert SystemSetting.get("min_group_size") == "10"
        assert SystemSetting.get("survey_open") == "false"
        assert SystemSetting.get("current_survey_period") == "2027-Q1"  # normalised to upper case
        assert db.session.get(SystemSetting, "alpha").updated_by == _user("admin").id
    assert b"Acme Ltd" in response.data  # organization name shown in the navbar


@pytest.mark.parametrize("field, value, message", [
    ("alpha", "0.5", b"between 0.001 and 0.10"),
    ("alpha", "0", b"between 0.001 and 0.10"),
    ("correction_method", "holm", b"Not a valid choice"),
    ("min_sample_size", "5", b"between 10 and 10000"),
    ("min_group_size", "1", b"between 2 and 1000"),
    ("min_group_size", "60", b"cannot be larger than the minimum sample size"),
    ("current_survey_period", "2027-Q5", b"must look like 2026-Q4"),
])
def test_invalid_settings_rejected_and_nothing_saved(app, admin_client, field, value, message):
    data = dict(VALID_SETTINGS, **{field: value})
    response = admin_client.post("/admin/settings", data=data, follow_redirects=True)
    assert message in response.data
    with app.app_context():
        assert SystemSetting.get("alpha") == "0.05"  # all-or-nothing: defaults untouched
        assert SystemSetting.get("organization_name") == "Demo Organization"


# ---------------------------------------------------------- backup/restore
def _table_names(path):
    conn = sqlite3.connect(path)
    try:
        return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    finally:
        conn.close()


def test_backup_creates_valid_sqlite_file_and_record(app, admin_client):
    response = admin_client.post("/admin/backups", data={"note": "before demo"}, follow_redirects=True)
    assert b"Backup created" in response.data
    with app.app_context():
        record = db.session.scalar(db.select(BackupRecord))
        assert record.note == "before demo"
        assert record.created_by == _user("admin").id
        path = Path(record.file_path)
        assert path.parent == app.config["BACKUP_DIR"]
        assert set(db.metadata.tables) <= _table_names(path)


def test_backup_restore_round_trip(app, admin_client):
    admin_client.post("/admin/backups", data={"note": "snapshot"})
    with app.app_context():
        snapshot = db.session.scalar(db.select(BackupRecord))
        snapshot_id = snapshot.id

    # Change the data after the backup...
    admin_client.post("/admin/departments/new", data={"name": "Temporary"})
    with app.app_context():
        assert _dept("Temporary") is not None

    # ...then restore: the change disappears.
    response = admin_client.post(f"/admin/backups/{snapshot_id}/restore", follow_redirects=True)
    assert b"Database restored" in response.data
    with app.app_context():
        assert _dept("Temporary") is None
        assert _dept("Sales") is not None
        records = db.session.scalars(db.select(BackupRecord).order_by(BackupRecord.id)).all()
        notes = [r.note for r in records]
        # Both the restored snapshot and the safety backup stay listed, even though the
        # restored file itself was taken before either record existed.
        assert notes == ["snapshot", "Automatic safety backup before restore"]
        safety = next(r for r in records if r.note == "Automatic safety backup before restore")
        # The safety backup still contains the data that was replaced.
        conn = sqlite3.connect(safety.file_path)
        try:
            assert conn.execute("SELECT count(*) FROM departments WHERE name='Temporary'").fetchone()[0] == 1
        finally:
            conn.close()
    # The admin is still logged in after the restore.
    assert admin_client.get("/admin/dashboard").status_code == 200


def test_restore_upload_of_valid_backup(app, admin_client):
    admin_client.post("/admin/backups")
    with app.app_context():
        content = Path(db.session.scalar(db.select(BackupRecord)).file_path).read_bytes()
    admin_client.post("/admin/departments/new", data={"name": "Temporary"})
    response = admin_client.post("/admin/backups/restore-upload",
                                 data={"backup_file": (io.BytesIO(content), "mybackup.db")},
                                 content_type="multipart/form-data", follow_redirects=True)
    assert b"Database restored" in response.data
    with app.app_context():
        assert _dept("Temporary") is None


def test_restore_rejects_non_sqlite_file(app, admin_client):
    admin_client.post("/admin/departments/new", data={"name": "KeepMe"})
    response = admin_client.post("/admin/backups/restore-upload",
                                 data={"backup_file": (io.BytesIO(b"definitely not a database"), "fake.db")},
                                 content_type="multipart/form-data", follow_redirects=True)
    assert b"not a SQLite database" in response.data
    with app.app_context():
        assert _dept("KeepMe") is not None
        assert db.session.scalar(db.select(BackupRecord)) is None  # no safety backup: rejected before that step


def test_restore_rejects_sqlite_from_another_application(app, admin_client, tmp_path):
    other = tmp_path / "other.db"
    conn = sqlite3.connect(other)
    conn.execute("CREATE TABLE users (id INTEGER PRIMARY KEY)")
    conn.commit()
    conn.close()
    response = admin_client.post("/admin/backups/restore-upload",
                                 data={"backup_file": (io.BytesIO(other.read_bytes()), "other.db")},
                                 content_type="multipart/form-data", follow_redirects=True)
    assert b"Missing tables" in response.data


def test_restore_rejects_wrong_extension(admin_client):
    response = admin_client.post("/admin/backups/restore-upload",
                                 data={"backup_file": (io.BytesIO(b"x"), "data.csv")},
                                 content_type="multipart/form-data", follow_redirects=True)
    assert b"must be .db, .sqlite or .sqlite3" in response.data


def test_restore_refuses_file_outside_backups_folder(app, admin_client, tmp_path):
    with app.app_context():
        record = BackupRecord(file_path=str(tmp_path / "elsewhere.db"), created_by=_user("admin").id)
        db.session.add(record)
        db.session.commit()
        record_id = record.id
    assert admin_client.post(f"/admin/backups/{record_id}/restore").status_code == 400


# -------------------------------------------------------------- repository
def _make_dataset(app, name="IBM", records=3, active=False):
    with app.app_context():
        upload_dir = Path(app.config["UPLOAD_DIR"])
        upload_dir.mkdir(parents=True, exist_ok=True)
        raw = upload_dir / f"{name}.csv"
        raw.write_text("raw csv")
        dataset = EmployeeDataset(name=name, original_filename=f"{name}.csv", stored_path=str(raw),
                                  uploaded_by=_user("hr").id, status="cleaned", is_active=active,
                                  raw_row_count=records, clean_row_count=records)
        db.session.add(dataset)
        db.session.flush()
        for i in range(records):
            db.session.add(EmployeeRecord(dataset_id=dataset.id, employee_number=i + 1, job_satisfaction=3))
        db.session.commit()
        return dataset.id, raw


def test_repository_shows_counts_and_integrity(app, admin_client):
    _make_dataset(app, records=3)
    page = admin_client.get("/admin/repository").data.decode()
    assert "IBM" in page
    assert "<code>employee_records</code></td><td class=\"table-numeric\">3</td>" in page
    assert "integrity_check returned ok" in page


def test_repository_empty_state(admin_client):
    assert b"No datasets have been imported." in admin_client.get("/admin/repository").data


def test_archive_dataset(app, admin_client):
    dataset_id, _ = _make_dataset(app, active=True)
    admin_client.post(f"/admin/repository/datasets/{dataset_id}/archive")
    with app.app_context():
        dataset = db.session.get(EmployeeDataset, dataset_id)
        assert dataset.status == "archived" and not dataset.is_active
        assert db.session.scalar(db.select(db.func.count(EmployeeRecord.id))) == 3  # data kept


def test_delete_dataset_cascades_records_and_removes_raw_file(app, admin_client):
    dataset_id, raw = _make_dataset(app, records=4)
    response = admin_client.post(f"/admin/repository/datasets/{dataset_id}/delete", follow_redirects=True)
    assert b"4 records removed" in response.data
    with app.app_context():
        assert db.session.get(EmployeeDataset, dataset_id) is None
        assert db.session.scalar(db.select(db.func.count(EmployeeRecord.id))) == 0
    assert not raw.exists()


def test_cannot_delete_dataset_used_by_analysis(app, admin_client):
    dataset_id, raw = _make_dataset(app)
    with app.app_context():
        db.session.add(AnalysisResult(analysis_type="attrition", data_source="historical",
                                      dataset_id=dataset_id, created_by=_user("hr").id))
        db.session.commit()
    response = admin_client.post(f"/admin/repository/datasets/{dataset_id}/delete", follow_redirects=True)
    assert b"Archive it instead" in response.data
    with app.app_context():
        assert db.session.get(EmployeeDataset, dataset_id) is not None
    assert raw.exists()


def test_sidebar_shows_admin_links(admin_client):
    page = admin_client.get("/admin/dashboard").data
    for href in (b"/admin/users", b"/admin/departments", b"/admin/settings", b"/admin/backups", b"/admin/repository"):
        assert href in page
