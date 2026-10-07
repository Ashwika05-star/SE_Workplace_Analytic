"""Validation and cleaning of the IBM HR CSV (CLAUDE.md Section 7).

Pure pandas — no Flask, no database — so every rule is unit-testable on a DataFrame.

Row-number convention (shown in the UI and every report): row numbers are **1-based data
rows; the header line is not counted** — "row 1" is the first line *after* the header.

The DataFrame is read with every cell as text (`dtype=str`) so that validation sees
exactly what is in the file: nothing is converted, filled or dropped while validating.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Optional

import pandas as pd

ROW_NUMBER_CONVENTION = ("Row numbers are 1-based data rows: the header line is not counted, "
                         "so row 1 is the first line after the header.")
ROW = "__row"  # helper column holding each row's original 1-based data-row number

# IBM column name -> employee_records column name. Every one of these is required.
COLUMN_MAP = {
    "Age": "age",
    "Attrition": "attrition",
    "BusinessTravel": "business_travel",
    "Department": "department_name",
    "DistanceFromHome": "distance_from_home",
    "Education": "education",
    "EducationField": "education_field",
    "EmployeeNumber": "employee_number",
    "EnvironmentSatisfaction": "environment_satisfaction",
    "Gender": "gender",
    "JobInvolvement": "job_involvement",
    "JobLevel": "job_level",
    "JobRole": "job_role",
    "JobSatisfaction": "job_satisfaction",
    "MaritalStatus": "marital_status",
    "MonthlyIncome": "monthly_income",
    "NumCompaniesWorked": "num_companies_worked",
    "OverTime": "overtime",
    "PercentSalaryHike": "percent_salary_hike",
    "PerformanceRating": "performance_rating",
    "RelationshipSatisfaction": "relationship_satisfaction",
    "StockOptionLevel": "stock_option_level",
    "TotalWorkingYears": "total_working_years",
    "TrainingTimesLastYear": "training_times_last_year",
    "WorkLifeBalance": "work_life_balance",
    "YearsAtCompany": "years_at_company",
    "YearsInCurrentRole": "years_in_current_role",
    "YearsSinceLastPromotion": "years_since_last_promotion",
    "YearsWithCurrManager": "years_with_curr_manager",
}
REQUIRED_COLUMNS = list(COLUMN_MAP)

# Recognised IBM columns that are deliberately not stored, with the reason that is logged.
IGNORED_COLUMNS = {
    "EmployeeCount": "Constant in every row (always 1), so it carries no information.",
    "Over18": "Constant in every row (always 'Y'), so it carries no information.",
    "StandardHours": "Constant in every row (always 80), so it carries no information.",
    "DailyRate": "Not meaningful for this analysis (undocumented pay-rate field, not used).",
    "HourlyRate": "Not meaningful for this analysis (undocumented pay-rate field, not used).",
    "MonthlyRate": "Not meaningful for this analysis (undocumented pay-rate field, not used).",
}

BINARY_COLUMNS = ("Attrition", "OverTime")
BINARY_VALUES = ("Yes", "No")
CATEGORICAL_VALUES = {
    "BusinessTravel": ("Travel_Rarely", "Travel_Frequently", "Non-Travel"),
    "Gender": ("Male", "Female"),
    "MaritalStatus": ("Single", "Married", "Divorced"),
    "Department": ("Sales", "Research & Development", "Human Resources"),
}
FREE_TEXT_COLUMNS = ("EducationField", "JobRole")
NUMERIC_COLUMNS = [c for c in REQUIRED_COLUMNS
                   if c not in BINARY_COLUMNS and c not in CATEGORICAL_VALUES and c not in FREE_TEXT_COLUMNS]

ONE_TO_FOUR = ("EnvironmentSatisfaction", "JobSatisfaction", "RelationshipSatisfaction",
               "WorkLifeBalance", "JobInvolvement", "PerformanceRating")
NON_NEGATIVE = ("DistanceFromHome", "NumCompaniesWorked", "PercentSalaryHike", "TotalWorkingYears",
                "TrainingTimesLastYear", "YearsAtCompany", "YearsInCurrentRole",
                "YearsSinceLastPromotion", "YearsWithCurrManager")
# (min, max) inclusive; None = unbounded.
RANGES = {
    **{c: (1, 4) for c in ONE_TO_FOUR},
    "Education": (1, 5),
    "JobLevel": (1, 5),
    "StockOptionLevel": (0, 3),
    "Age": (18, 70),
    **{c: (0, None) for c in NON_NEGATIVE},
    "MonthlyIncome": (1, None),  # > 0
    "EmployeeNumber": (1, None),
}

# Checks whose failures would make stored data wrong; they must be resolved before storing.
BLOCKING_CHECKS = ("numeric_types", "binary_values", "categorical_values", "ranges",
                   "missing_values", "duplicate_employee_numbers")

CLEANING_OPTIONS = {
    "normalize_text": "Normalize text (trim whitespace; fix the capitalisation of Yes/No and category values)",
    "remove_exact_duplicates": "Remove exact duplicate rows (keep the first)",
    "remove_duplicate_employee_numbers": "Remove rows with a duplicate EmployeeNumber (keep the first)",
    "remove_missing": "Remove rows with missing values in required columns",
    "remove_invalid": "Remove rows with invalid or out-of-range values in required columns",
}
# Order in which selected options are applied (normalising first lets it rescue rows
# that would otherwise be counted as invalid).
CLEANING_ORDER = ("normalize_text", "remove_exact_duplicates", "remove_duplicate_employee_numbers",
                  "remove_missing", "remove_invalid")

_INTEGER = re.compile(r"^[+-]?\d+(\.0+)?$")


# ---------------------------------------------------------------- reading
def read_csv(path: Path) -> tuple[Optional[pd.DataFrame], Optional[str]]:
    """Read a CSV with every cell as text. Returns (df, None) or (None, error message).

    `utf-8-sig` removes the invisible byte-order mark at the start of the IBM file,
    which would otherwise make the first column name 'ï»¿Age' instead of 'Age'.
    """
    try:
        df = pd.read_csv(path, dtype=str, keep_default_na=False, na_filter=False, encoding="utf-8-sig")
    except pd.errors.EmptyDataError:
        return None, "The file is empty."
    except (pd.errors.ParserError, UnicodeDecodeError, ValueError) as exc:
        return None, f"The file could not be parsed as CSV ({type(exc).__name__})."
    df.columns = [str(c).strip() for c in df.columns]
    df = df.reset_index(drop=True)
    df[ROW] = range(1, len(df) + 1)
    return df, None


# --------------------------------------------------------------- helpers
def _is_missing(series: pd.Series) -> pd.Series:
    return series.astype(str).str.strip() == ""


def _as_int(value: str) -> Optional[int]:
    text = str(value).strip()
    return int(float(text)) if _INTEGER.match(text) else None


def _rows(df: pd.DataFrame, mask: pd.Series) -> list:
    return [int(r) for r in df.loc[mask, ROW].tolist()]


def _check(check_id: str, name: str, status: str, message: str, rows=None, details=None) -> dict:
    return {"id": check_id, "name": name, "status": status, "message": message,
            "rows": sorted(set(rows or [])), "details": details or {}}


# ----------------------------------------------------------- the checks
def _problem_masks(df: pd.DataFrame) -> dict:
    """Per-check boolean masks of problem rows, shared by validation and cleaning so both
    always agree on what 'invalid' means."""
    present = [c for c in REQUIRED_COLUMNS if c in df.columns]
    masks = {"numeric_types": {}, "binary_values": {}, "categorical_values": {}, "ranges": {}, "missing_values": {}}
    for col in present:
        missing = _is_missing(df[col])
        masks["missing_values"][col] = missing
        if col in NUMERIC_COLUMNS:
            parsed = df[col].map(_as_int)
            masks["numeric_types"][col] = ~missing & parsed.isna()
            if col in RANGES:
                low, high = RANGES[col]
                ok_number = parsed.notna()
                values = parsed.where(ok_number, 0).astype(int)
                out = pd.Series(False, index=df.index)
                if low is not None:
                    out |= ok_number & (values < low)
                if high is not None:
                    out |= ok_number & (values > high)
                masks["ranges"][col] = out
        elif col in BINARY_COLUMNS:
            masks["binary_values"][col] = ~missing & ~df[col].isin(BINARY_VALUES)
        elif col in CATEGORICAL_VALUES:
            masks["categorical_values"][col] = ~missing & ~df[col].isin(CATEGORICAL_VALUES[col])
    return masks


def _combined(masks_for_check: dict, index) -> pd.Series:
    combined = pd.Series(False, index=index)
    for mask in masks_for_check.values():
        combined |= mask
    return combined


def validate_dataframe(df: Optional[pd.DataFrame], parse_error: Optional[str] = None) -> dict:
    """Run every Section 7 check. Read-only: the DataFrame is never modified."""
    report = {
        "fatal": False,
        "fatal_errors": [],
        "row_count": 0 if df is None else int(len(df)),
        "column_count": 0 if df is None else int(len([c for c in df.columns if c != ROW])),
        "row_number_convention": ROW_NUMBER_CONVENTION,
        "ignored_columns": [],
        "unknown_columns": [],
        "checks": [],
    }
    if df is None:
        report["fatal"] = True
        report["fatal_errors"].append(parse_error or "The file could not be parsed as CSV.")
        report["checks"].append(_check("parse", "File is a readable CSV", "fail", report["fatal_errors"][0]))
        return _finish(report)
    report["checks"].append(_check("parse", "File is a readable CSV", "pass", "The file was read successfully."))

    if len(df) == 0:
        report["fatal"] = True
        report["fatal_errors"].append("The file has a header but no data rows.")
        report["checks"].append(_check("row_count", "File contains data rows", "fail", "Zero data rows."))
        return _finish(report)
    report["checks"].append(_check("row_count", "File contains data rows", "pass", f"{len(df)} data rows."))

    columns = [c for c in df.columns if c != ROW]
    missing_cols = [c for c in REQUIRED_COLUMNS if c not in columns]
    report["ignored_columns"] = [{"column": c, "reason": IGNORED_COLUMNS[c]} for c in columns if c in IGNORED_COLUMNS]
    report["unknown_columns"] = [c for c in columns if c not in COLUMN_MAP and c not in IGNORED_COLUMNS]
    if missing_cols:
        report["fatal"] = True
        report["fatal_errors"].append("Required column(s) missing: " + ", ".join(missing_cols))
        report["checks"].append(_check("required_columns", "All required columns present", "fail",
                                       f"{len(missing_cols)} required column(s) missing.",
                                       details={"missing": missing_cols}))
        return _finish(report)
    report["checks"].append(_check("required_columns", "All required columns present", "pass",
                                   f"All {len(REQUIRED_COLUMNS)} required columns found."))

    masks = _problem_masks(df)
    labels = {
        "numeric_types": ("Numeric columns contain whole numbers", "non-numeric value(s)"),
        "binary_values": ("Attrition and OverTime are Yes or No", "value(s) other than Yes/No"),
        "categorical_values": ("BusinessTravel, Gender, MaritalStatus, Department use allowed values",
                               "value(s) outside the allowed categories"),
        "ranges": ("Values within valid ranges", "out-of-range value(s)"),
        "missing_values": ("No missing values in required columns", "missing value(s)"),
    }
    for check_id, (name, problem) in labels.items():
        per_col = {col: _rows(df, m) for col, m in masks[check_id].items() if m.any()}
        rows = [r for rs in per_col.values() for r in rs]
        if check_id == "missing_values":
            details = {"missing_per_column": {col: int(m.sum()) for col, m in masks[check_id].items()},
                       "rows_per_column": per_col}
        else:
            details = {"rows_per_column": per_col}
        if per_col:
            message = f"{len(rows)} {problem} in {len(set(rows))} row(s): " + ", ".join(
                f"{col} ({len(rs)})" for col, rs in per_col.items())
            report["checks"].append(_check(check_id, name, "fail", message, rows, details))
        else:
            report["checks"].append(_check(check_id, name, "pass", "No problems found.", details=details))

    data_cols = [c for c in columns]
    dup_rows = df.duplicated(subset=data_cols, keep="first")
    report["checks"].append(_check(
        "duplicate_rows", "No exact duplicate rows", "warning" if dup_rows.any() else "pass",
        f"{int(dup_rows.sum())} row(s) are exact copies of an earlier row." if dup_rows.any() else "No exact duplicates.",
        _rows(df, dup_rows)))

    dup_ids = df.duplicated(subset=["EmployeeNumber"], keep="first") & ~_is_missing(df["EmployeeNumber"])
    report["checks"].append(_check(
        "duplicate_employee_numbers", "EmployeeNumber is unique", "fail" if dup_ids.any() else "pass",
        f"{int(dup_ids.sum())} row(s) repeat an EmployeeNumber already used earlier." if dup_ids.any()
        else "Every EmployeeNumber is unique.", _rows(df, dup_ids)))

    report["checks"].append(_logical_check(df))
    report["checks"].append(_constant_check(df))
    return _finish(report)


def _logical_check(df: pd.DataFrame) -> dict:
    """YearsInCurrentRole <= YearsAtCompany <= TotalWorkingYears. Warning only: such rows
    may be data-entry errors but are never removed automatically."""
    cur, comp, total = (df[c].map(_as_int) for c in ("YearsInCurrentRole", "YearsAtCompany", "TotalWorkingYears"))
    usable = cur.notna() & comp.notna() & total.notna()
    bad = usable & ((cur.where(usable, 0) > comp.where(usable, 0)) | (comp.where(usable, 0) > total.where(usable, 0)))
    if bad.any():
        return _check("logical_consistency", "YearsInCurrentRole ≤ YearsAtCompany ≤ TotalWorkingYears", "warning",
                      f"{int(bad.sum())} row(s) break this rule. Shown for review; never removed automatically.",
                      _rows(df, bad))
    return _check("logical_consistency", "YearsInCurrentRole ≤ YearsAtCompany ≤ TotalWorkingYears", "pass",
                  "All rows consistent.")


def _constant_check(df: pd.DataFrame) -> dict:
    constant = [c for c in REQUIRED_COLUMNS
                if df.loc[~_is_missing(df[c]), c].str.strip().nunique() <= 1]
    if constant:
        return _check("constant_columns", "No constant required columns", "warning",
                      "Same value in every row (cannot show any relationship): " + ", ".join(constant),
                      details={"columns": constant})
    return _check("constant_columns", "No constant required columns", "pass", "Every required column varies.")


def _finish(report: dict) -> dict:
    statuses = [c["status"] for c in report["checks"]]
    report["summary"] = {s: statuses.count(s) for s in ("pass", "warning", "fail")}
    report["blocking_problems"] = [c["id"] for c in report["checks"]
                                   if c["status"] == "fail" and c["id"] in BLOCKING_CHECKS]
    return report


# ---------------------------------------------------------------- cleaning
def _normalize(df: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Trim whitespace everywhere; map Yes/No and category values case-insensitively to
    their canonical spelling. Only fixes spelling — never invents a value."""
    df = df.copy()
    changed_rows: set = set()
    changed_cells = 0
    for col in [c for c in df.columns if c != ROW]:
        original = df[col].astype(str)
        new = original.str.strip()
        allowed = BINARY_VALUES if col in BINARY_COLUMNS else CATEGORICAL_VALUES.get(col)
        if allowed:
            lookup = {v.lower(): v for v in allowed}
            new = new.map(lambda v, lookup=lookup: lookup.get(v.lower(), v))
        diff = original != new
        if diff.any():
            changed_cells += int(diff.sum())
            changed_rows.update(_rows(df, diff))
            df[col] = new
    return df, {"cells_changed": changed_cells, "rows": sorted(changed_rows)}


def clean_dataframe(df: pd.DataFrame, options: list) -> tuple[pd.DataFrame, dict]:
    """Apply only the options the HR Manager selected, in a fixed order, logging every
    change with original row numbers and before/after counts.

    There is deliberately no imputation option: a missing value is either kept (and the
    dataset cannot be stored until it is dealt with) or its whole row is removed.
    """
    unknown = [o for o in options if o not in CLEANING_OPTIONS]
    if unknown:
        raise ValueError(f"Unknown cleaning option(s): {unknown}")
    steps = []
    work = df.copy()
    for option in CLEANING_ORDER:
        if option not in options:
            continue
        before = len(work)
        if option == "normalize_text":
            work, info = _normalize(work)
            steps.append({"option": option, "label": CLEANING_OPTIONS[option], "before": before,
                          "after": len(work), "rows": info["rows"], "cells_changed": info["cells_changed"],
                          "description": f"{info['cells_changed']} cell(s) in {len(info['rows'])} row(s) normalised; "
                                         "no rows removed."})
            continue
        if option == "remove_exact_duplicates":
            data_cols = [c for c in work.columns if c != ROW]
            drop = work.duplicated(subset=data_cols, keep="first")
        elif option == "remove_duplicate_employee_numbers":
            drop = work.duplicated(subset=["EmployeeNumber"], keep="first") & ~_is_missing(work["EmployeeNumber"])
        elif option == "remove_missing":
            drop = _combined(_problem_masks(work)["missing_values"], work.index)
        else:  # remove_invalid
            masks = _problem_masks(work)
            drop = pd.Series(False, index=work.index)
            for check in ("numeric_types", "binary_values", "categorical_values", "ranges"):
                drop |= _combined(masks[check], work.index)
        removed = _rows(work, drop)
        work = work.loc[~drop].copy()
        steps.append({"option": option, "label": CLEANING_OPTIONS[option], "before": before, "after": len(work),
                      "rows": removed, "description": f"{len(removed)} row(s) removed."})
    return work, {"options_selected": [o for o in CLEANING_ORDER if o in options], "steps": steps,
                  "row_number_convention": ROW_NUMBER_CONVENTION,
                  "rows_before": int(len(df)), "rows_after": int(len(work)),
                  "ignored_columns": [{"column": c, "reason": IGNORED_COLUMNS[c]}
                                      for c in df.columns if c in IGNORED_COLUMNS]}


def to_records(df: pd.DataFrame) -> list:
    """Convert a cleaned, problem-free DataFrame into dicts for EmployeeRecord rows."""
    records = []
    for _, row in df.iterrows():
        record = {}
        for ibm, column in COLUMN_MAP.items():
            value = str(row[ibm]).strip()
            if ibm in BINARY_COLUMNS:
                record[column] = value == "Yes"
            elif ibm in NUMERIC_COLUMNS:
                record[column] = _as_int(value)
            else:
                record[column] = value
        records.append(record)
    return records
