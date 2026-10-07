"""Dataset import, validation, cleaning and storing (CLAUDE.md Section 7)."""
import io
from pathlib import Path

import pytest

from app_core.extensions import db
from models import EmployeeDataset, EmployeeRecord
from tests.conftest import login
from utils.dataset_validation import clean_dataframe, read_csv, validate_dataframe

DATA = Path(__file__).resolve().parent / "data"
IBM = Path(__file__).resolve().parent.parent / "sample_data" / "WA_Fn-UseC_-HR-Employee-Attrition.csv"


def _report(name):
    df, error = read_csv(DATA / name)
    return validate_dataframe(df, error)


def _check(report, check_id):
    return next(c for c in report["checks"] if c["id"] == check_id)


def _upload(client, name, content=None, filename=None):
    content = content if content is not None else (DATA / name).read_bytes()
    return client.post("/hr/datasets/upload", data={"name": name, "csv_file": (io.BytesIO(content), filename or name)},
                       content_type="multipart/form-data", follow_redirects=True)


def _dataset(name):
    return db.session.scalar(db.select(EmployeeDataset).filter_by(name=name).order_by(EmployeeDataset.id.desc()))


@pytest.fixture()
def hr_client(client):
    login(client, "hr")
    return client


# ------------------------------------------------------- validation (unit)
def test_valid_sample_passes_every_check():
    report = _report("valid_sample.csv")
    assert not report["fatal"]
    assert report["row_count"] == 40
    assert report["summary"] == {"pass": 12, "warning": 0, "fail": 0}
    assert {c["column"] for c in report["ignored_columns"]} == {
        "EmployeeCount", "Over18", "StandardHours", "DailyRate", "HourlyRate", "MonthlyRate"}
    assert all(c["reason"] for c in report["ignored_columns"])


def test_missing_columns_is_fatal():
    report = _report("missing_columns.csv")
    assert report["fatal"]
    assert _check(report, "required_columns")["details"]["missing"] == ["Attrition", "JobSatisfaction"]


def test_zero_data_rows_is_fatal(tmp_path):
    header_only = tmp_path / "empty.csv"
    header_only.write_text((DATA / "valid_sample.csv").read_text().splitlines()[0] + "\n")
    df, error = read_csv(header_only)
    report = validate_dataframe(df, error)
    assert report["fatal"] and "no data rows" in report["fatal_errors"][0]


def test_unparseable_file_is_fatal(tmp_path):
    bad = tmp_path / "bad.csv"
    bad.write_bytes(b"\xff\xfe\x00garbage\x00\x01")
    df, error = read_csv(bad)
    report = validate_dataframe(df, error)
    assert report["fatal"] and df is None


def test_missing_values_check_reports_rows_and_counts():
    check = _check(_report("missing_values.csv"), "missing_values")
    assert check["status"] == "fail"
    assert check["rows"] == [3, 7]  # 1-based data rows, header not counted
    assert check["details"]["missing_per_column"]["JobSatisfaction"] == 1
    assert check["details"]["missing_per_column"]["MonthlyIncome"] == 1


def test_duplicate_checks():
    report = _report("duplicates.csv")
    assert _check(report, "duplicate_rows")["rows"] == [11]
    assert _check(report, "duplicate_rows")["status"] == "warning"
    assert _check(report, "duplicate_employee_numbers")["rows"] == [11, 12]
    assert _check(report, "duplicate_employee_numbers")["status"] == "fail"


def test_invalid_value_checks_each_find_their_row():
    report = _report("invalid_values.csv")
    assert _check(report, "ranges")["rows"] == [2, 4]                 # JobSatisfaction=5, Age=15
    assert _check(report, "ranges")["details"]["rows_per_column"] == {"Age": [4], "JobSatisfaction": [2]}
    assert _check(report, "binary_values")["rows"] == [6]             # Attrition='Maybe'
    assert _check(report, "numeric_types")["rows"] == [8]             # MonthlyIncome='abc'
    assert _check(report, "categorical_values")["rows"] == [9]        # Gender='male '
    logical = _check(report, "logical_consistency")
    assert logical["status"] == "warning" and logical["rows"] == [10]


def test_constant_column_warning():
    # The first 10 fixture rows all have JobSatisfaction = 1.
    check = _check(_report("missing_values.csv"), "constant_columns")
    assert check["status"] == "warning" and "JobSatisfaction" in check["details"]["columns"]


def test_validation_is_read_only():
    df, _ = read_csv(DATA / "invalid_values.csv")
    before = df.copy()
    validate_dataframe(df)
    assert df.equals(before)


# --------------------------------------------------------- cleaning (unit)
def test_cleaning_options_and_log():
    df, _ = read_csv(DATA / "invalid_values.csv")
    cleaned, log = clean_dataframe(df, ["normalize_text", "remove_invalid"])
    steps = {s["option"]: s for s in log["steps"]}
    assert steps["normalize_text"]["rows"] == [9] and steps["normalize_text"]["after"] == 10
    assert steps["remove_invalid"]["rows"] == [2, 4, 6, 8]
    assert (steps["remove_invalid"]["before"], steps["remove_invalid"]["after"]) == (10, 6)
    assert cleaned.loc[cleaned["__row"] == 9, "Gender"].item() == "Male"
    # Row 10 (logical-consistency warning) is never removed automatically.
    assert 10 in cleaned["__row"].tolist()


def test_cleaning_without_options_changes_nothing():
    df, _ = read_csv(DATA / "invalid_values.csv")
    cleaned, log = clean_dataframe(df, [])
    assert log["steps"] == [] and cleaned.equals(df)


def test_duplicate_cleaning_keeps_first_occurrence():
    df, _ = read_csv(DATA / "duplicates.csv")
    cleaned, log = clean_dataframe(df, ["remove_exact_duplicates", "remove_duplicate_employee_numbers"])
    assert [s["rows"] for s in log["steps"]] == [[11], [12]]
    assert cleaned["__row"].tolist() == list(range(1, 11))


def test_no_imputation_missing_values_are_never_filled():
    df, _ = read_csv(DATA / "missing_values.csv")
    # Every option except removing missing rows: the blanks must still be blank.
    cleaned, _ = clean_dataframe(df, ["normalize_text", "remove_exact_duplicates",
                                      "remove_duplicate_employee_numbers", "remove_invalid"])
    assert cleaned.loc[cleaned["__row"] == 3, "JobSatisfaction"].item() == ""
    assert cleaned.loc[cleaned["__row"] == 7, "MonthlyIncome"].item() == ""
    # Removing missing rows drops them entirely rather than filling them.
    cleaned, log = clean_dataframe(df, ["remove_missing"])
    assert log["steps"][0]["rows"] == [3, 7] and len(cleaned) == 8


def test_unknown_cleaning_option_rejected():
    df, _ = read_csv(DATA / "valid_sample.csv")
    with pytest.raises(ValueError):
        clean_dataframe(df, ["fill_with_mean"])


# --------------------------------------------------------- workflow (HTTP)
def test_upload_saves_raw_file_unchanged(app, hr_client):
    response = _upload(hr_client, "valid_sample.csv")
    assert b"File uploaded and validated." in response.data
    with app.app_context():
        dataset = _dataset("valid_sample.csv")
        assert dataset.status == "validated" and dataset.raw_row_count == 40
        stored = Path(dataset.stored_path)
        assert stored.parent == app.config["UPLOAD_DIR"]
        assert stored.read_bytes() == (DATA / "valid_sample.csv").read_bytes()


def test_upload_rejects_non_csv(app, hr_client):
    response = _upload(hr_client, "notes.txt", b"hello", "notes.txt")
    assert b"Only .csv files can be uploaded." in response.data
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(EmployeeDataset.id))) == 0


def test_fatal_upload_is_rejected_and_cannot_be_cleaned(app, hr_client):
    response = _upload(hr_client, "missing_columns.csv")
    assert b"rejected" in response.data and b"Required column(s) missing" in response.data
    with app.app_context():
        dataset = _dataset("missing_columns.csv")
        assert dataset.status == "uploaded"
        dataset_id = dataset.id
    response = hr_client.post(f"/hr/datasets/{dataset_id}/clean", data={"options": ["normalize_text"]},
                              follow_redirects=True)
    assert b"Only a validated dataset" in response.data


def test_full_workflow_clean_store_activate(app, hr_client):
    _upload(hr_client, "invalid_values.csv")
    with app.app_context():
        dataset_id = _dataset("invalid_values.csv").id

    # Storing before previewing is refused.
    assert b"Preview the cleaning first" in hr_client.post(f"/hr/datasets/{dataset_id}/store", follow_redirects=True).data

    # Normalising alone leaves invalid rows: preview says it cannot be stored.
    response = hr_client.post(f"/hr/datasets/{dataset_id}/clean", data={"options": ["normalize_text"]},
                              follow_redirects=True)
    assert b"Problems remain" in response.data
    assert b"This dataset still has problems" in hr_client.post(f"/hr/datasets/{dataset_id}/store",
                                                                 follow_redirects=True).data
    with app.app_context():
        assert db.session.scalar(db.select(db.func.count(EmployeeRecord.id))) == 0

    # Normalise + remove invalid: 6 rows, shown in the log, then stored.
    response = hr_client.post(f"/hr/datasets/{dataset_id}/clean",
                              data={"options": ["normalize_text", "remove_invalid"]}, follow_redirects=True)
    assert b"Cleaning log" in response.data and b"Ready to store 6 of 10 rows" in response.data
    response = hr_client.post(f"/hr/datasets/{dataset_id}/store", follow_redirects=True)
    assert b"6 records stored." in response.data
    with app.app_context():
        dataset = db.session.get(EmployeeDataset, dataset_id)
        assert dataset.status == "cleaned" and dataset.clean_row_count == 6
        records = db.session.scalars(db.select(EmployeeRecord).filter_by(dataset_id=dataset_id)).all()
        assert sorted(r.employee_number for r in records) == [1, 3, 5, 7, 9, 10]
        nine = next(r for r in records if r.employee_number == 9)
        assert nine.gender == "Male" and nine.attrition is True and nine.overtime is False
        assert dataset.cleaning_log["steps"][1]["rows"] == [2, 4, 6, 8]

    # A stored dataset cannot be stored again.
    assert b"Preview the cleaning first" in hr_client.post(f"/hr/datasets/{dataset_id}/store", follow_redirects=True).data

    # Set active.
    response = hr_client.post(f"/hr/datasets/{dataset_id}/activate", follow_redirects=True)
    assert b"is now the active dataset" in response.data


def test_only_one_dataset_active(app, hr_client):
    ids = []
    for name in ("valid_sample.csv", "duplicates.csv"):
        _upload(hr_client, name)
        with app.app_context():
            ids.append(_dataset(name).id)
    hr_client.post(f"/hr/datasets/{ids[0]}/clean", data={})
    hr_client.post(f"/hr/datasets/{ids[0]}/store")
    hr_client.post(f"/hr/datasets/{ids[1]}/clean",
                   data={"options": ["remove_exact_duplicates", "remove_duplicate_employee_numbers"]})
    hr_client.post(f"/hr/datasets/{ids[1]}/store")
    hr_client.post(f"/hr/datasets/{ids[0]}/activate")
    hr_client.post(f"/hr/datasets/{ids[1]}/activate")
    with app.app_context():
        active = db.session.scalars(db.select(EmployeeDataset).filter_by(is_active=True)).all()
        assert [d.id for d in active] == [ids[1]]
        assert db.session.get(EmployeeDataset, ids[0]).clean_row_count == 40
        assert db.session.get(EmployeeDataset, ids[1]).clean_row_count == 10


def test_cannot_activate_unstored_dataset(app, hr_client):
    _upload(hr_client, "valid_sample.csv")
    with app.app_context():
        dataset_id = _dataset("valid_sample.csv").id
    response = hr_client.post(f"/hr/datasets/{dataset_id}/activate", follow_redirects=True)
    assert b"Only a stored (cleaned) dataset can be made active." in response.data


def test_detail_page_shows_problems_for_each_bad_fixture(hr_client):
    expectations = {
        "missing_values.csv": b"missing value(s)",
        "duplicates.csv": b"repeat an EmployeeNumber",
        "invalid_values.csv": b"out-of-range value(s)",
        "missing_columns.csv": b"Required column(s) missing",
    }
    for name, text in expectations.items():
        assert text in _upload(hr_client, name).data, name


@pytest.mark.parametrize("role", ["employee", "admin"])
@pytest.mark.parametrize("url", ["/hr/datasets", "/hr/datasets/upload", "/hr/datasets/1"])
def test_dataset_pages_are_hr_only(client, role, url):
    login(client, role)
    assert client.get(url).status_code == 403


@pytest.mark.skipif(not IBM.exists(), reason="IBM CSV not present in sample_data/")
def test_ibm_dataset_imports(app, hr_client):
    response = _upload(hr_client, "ibm", IBM.read_bytes(), IBM.name)
    assert b"File uploaded and validated." in response.data
    with app.app_context():
        dataset_id = _dataset("ibm").id
    hr_client.post(f"/hr/datasets/{dataset_id}/clean", data={})
    assert b"1470 records stored." in hr_client.post(f"/hr/datasets/{dataset_id}/store", follow_redirects=True).data
