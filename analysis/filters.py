"""Optional analysis filters (department, gender, age band, job level, overtime).

Pure pandas. A filter whose column does not exist in the selected data source (e.g. gender
for live survey data) is not applied and is reported back, so nothing is silently ignored.
"""
from __future__ import annotations

import pandas as pd

AGE_BANDS = {"18-29": (18, 29), "30-39": (30, 39), "40-49": (40, 49), "50-59": (50, 59), "60+": (60, 200)}
FILTER_COLUMNS = {"department": "department_name", "gender": "gender", "age_band": "age",
                  "job_level": "job_level", "overtime": "overtime"}


def clean_filters(filters: dict) -> dict:
    """Keep only filters that were actually chosen (drop empty values)."""
    return {k: v for k, v in (filters or {}).items() if k in FILTER_COLUMNS and v not in (None, "", "all")}


def apply_filters(df: pd.DataFrame, filters: dict) -> tuple[pd.DataFrame, list]:
    """Return (filtered DataFrame, notes about filters that could not be applied)."""
    notes = []
    for key, value in clean_filters(filters).items():
        column = FILTER_COLUMNS[key]
        if column not in df.columns:
            notes.append(f"Filter '{key}' is not available for this data source and was not applied.")
            continue
        if key == "age_band":
            if value not in AGE_BANDS:
                notes.append(f"Unknown age band '{value}' was not applied.")
                continue
            low, high = AGE_BANDS[value]
            df = df[(df[column] >= low) & (df[column] <= high)]
        elif key == "job_level":
            df = df[df[column] == int(value)]
        elif key == "overtime":
            df = df[df[column] == (1 if str(value).lower() in ("yes", "1", "true") else 0)]
        else:
            df = df[df[column] == value]
    return df, notes
