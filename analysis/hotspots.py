"""Well-being Hotspot Map (Phase 11): departments × six well-being factors, showing the share of
low ratings (1–2) — or the share answering Yes for OverTime. Descriptive only: it is not a
prediction of who will leave."""
from __future__ import annotations

import pandas as pd

from .common import rate
from .variables import WELLBEING_ITEMS, get
from .visualization import Visualization

FACTORS = (*WELLBEING_ITEMS, "overtime")
DESCRIPTIVE_LABEL = "Descriptive — not a prediction."


def _low(series: pd.Series, factor: str) -> pd.Series:
    """True where the answer counts as a 'hotspot' signal: rating 1–2, or overtime = Yes."""
    return series == 1 if factor == "overtime" else series <= 2


def hotspot_map(df: pd.DataFrame, min_group_size: int, source_label: str) -> dict:
    factors = [{"name": f, "label": get(f).label, "measure": "% Yes" if f == "overtime" else "% rating 1–2"}
               for f in FACTORS if f in df.columns]
    rows = []
    if "department_name" in df.columns:
        for department, group in df.dropna(subset=["department_name"]).groupby("department_name"):
            cells = []
            for f in factors:
                values = group[f["name"]].dropna()
                n = int(len(values))
                hidden = n < min_group_size
                cells.append({"factor": f["name"], "n": n, "hidden": hidden,
                              "percent": None if hidden else rate(int(_low(values, f["name"]).sum()), n)})
            rows.append({"department": department, "n": int(len(group)), "cells": cells})
    figure = None
    if rows and factors:
        z = [[c["percent"] for c in r["cells"]] for r in rows]
        text = [["hidden" if c["hidden"] else f"{c['percent']:.0f}%" for c in r["cells"]] for r in rows]
        figure = Visualization().generate_graph("heatmap", {
            "x": [f["label"] for f in factors], "y": [r["department"] for r in rows], "z": z, "text": text,
            "zmin": 0, "zmax": 100, "scale": "sequential", "colorbar_title": "%", "heatmap_axes": True})
    return {"factors": factors, "rows": rows, "figure": figure, "min_group_size": min_group_size,
            "source_label": source_label, "label": DESCRIPTIVE_LABEL, "n": int(len(df))}


def benchmark_attrition_contrast(historical: pd.DataFrame) -> dict:
    """For each factor, the observed IBM attrition rate among employees with the 'hotspot' answer
    vs everyone else — a descriptive contrast, not a prediction."""
    contrast = {}
    if historical.empty or "attrition" not in historical.columns:
        return contrast
    for factor in FACTORS:
        frame = historical.dropna(subset=[factor, "attrition"])
        low = _low(frame[factor], factor)
        n_low, n_rest = int(low.sum()), int((~low).sum())
        left_low, left_rest = int(frame.loc[low, "attrition"].sum()), int(frame.loc[~low, "attrition"].sum())
        hotspot = "answering Yes" if factor == "overtime" else "rating it 1–2"
        rest = "answering No" if factor == "overtime" else "rating it 3–4"
        contrast[factor] = {
            "low_rate": rate(left_low, n_low), "n_low": n_low, "rest_rate": rate(left_rest, n_rest), "n_rest": n_rest,
            "text": (f"IBM benchmark: attrition was {rate(left_low, n_low)}% among employees {hotspot} (n = {n_low}) vs "
                     f"{rate(left_rest, n_rest)}% among those {rest} (n = {n_rest}). {DESCRIPTIVE_LABEL}")}
    return contrast
