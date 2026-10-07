"""Small helpers shared by the analysis subclasses (pure pandas)."""
from __future__ import annotations

from typing import Optional

import pandas as pd

from .variables import CONTINUOUS, ROLE_CONTEXT, WELLBEING_ITEMS, Variable

WBI_VARIABLE = Variable("wellbeing_index", "Well-Being Index (WBI)", CONTINUOUS, ROLE_CONTEXT, "WBI", (1, 4))


def present_items(df: pd.DataFrame) -> list:
    return [item for item in WELLBEING_ITEMS if item in df.columns]


def wellbeing_index(df: pd.DataFrame) -> pd.Series:
    """WBI = mean of the five 1–4 items; requires all five (NaN if any is missing)."""
    items = present_items(df)
    if len(items) < len(WELLBEING_ITEMS):
        return pd.Series(dtype=float, index=df.index)
    return df[list(WELLBEING_ITEMS)].astype(float).mean(axis=1, skipna=False)


def rate(part: int, whole: int) -> Optional[float]:
    return None if whole == 0 else round(100.0 * part / whole, 1)
