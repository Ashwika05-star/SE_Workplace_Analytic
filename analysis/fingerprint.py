"""Reproducibility certificate (Phase 11): a SHA-256 fingerprint of every input that determines
an analysis result, and a value-by-value comparison of a saved result with a re-run.

Pure Python: the controller collects the inputs from the database.
"""
from __future__ import annotations

import hashlib
import json
import math
from typing import Any, Optional

# Parts of a result that are presentation, not computed values (they may change with the UI theme).
IGNORED_KEYS = {"figure"}
TOLERANCE = 1e-9


def canonical_json(value: Any) -> str:
    """The same data always gives the same text: sorted keys, no whitespace."""
    return json.dumps(value, sort_keys=True, separators=(",", ":"), default=str)


def sha256(value: Any) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def fingerprint_inputs(analysis_type: str, data_source: str, dataset: Optional[dict], parameters: dict,
                       code_version: str) -> dict:
    """The inputs that define a result. `dataset` = {"id", "row_count", "cleaning_log"} or None."""
    return {
        "analysis_type": analysis_type,
        "data_source": data_source,
        "dataset_id": dataset["id"] if dataset else None,
        "dataset_row_count": dataset["row_count"] if dataset else None,
        "cleaning_log_sha256": sha256(dataset["cleaning_log"]) if dataset and dataset.get("cleaning_log") else None,
        "survey_period": parameters.get("survey_period"),
        "filters": parameters.get("filters") or {},
        "alpha": parameters.get("alpha"),
        "correction_method": parameters.get("correction_method"),
        "min_sample_size": parameters.get("min_sample_size"),
        "min_group_size": parameters.get("min_group_size"),
        "stratify_factor": parameters.get("stratify_factor"),
        "question_id": parameters.get("question_id"),
        "code_version": code_version,
    }


def compute_fingerprint(inputs: dict) -> str:
    return sha256(inputs)


def _flatten(value: Any, path: str = "") -> dict:
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if key in IGNORED_KEYS:
                continue
            out.update(_flatten(item, f"{path}.{key}" if path else str(key)))
        return out
    if isinstance(value, list):
        out = {}
        for index, item in enumerate(value):
            out.update(_flatten(item, f"{path}[{index}]"))
        return out
    return {path: value}


def _same(a: Any, b: Any) -> bool:
    if isinstance(a, bool) or isinstance(b, bool):
        return a == b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        if math.isnan(a) and math.isnan(b):
            return True
        return math.isclose(a, b, rel_tol=TOLERANCE, abs_tol=TOLERANCE)
    return a == b


def compare_results(saved: dict, rerun: dict, limit: int = 100) -> dict:
    """Every computed value of the saved result compared with the re-run.
    Returns {"compared", "differences": [{"path", "saved", "now"}], "difference_count"}."""
    old, new = _flatten(saved), _flatten(rerun)
    differences = []
    for path in sorted(set(old) | set(new)):
        a, b = old.get(path, "<missing>"), new.get(path, "<missing>")
        if not _same(a, b):
            differences.append({"path": path, "saved": a, "now": b})
    return {"compared": len(set(old) | set(new)), "difference_count": len(differences),
            "differences": differences[:limit]}


def compare_inputs(saved: Optional[dict], now: dict) -> list:
    if not saved:
        return [{"input": "fingerprint", "saved": None, "now": "(no fingerprint was stored for this result)"}]
    return [{"input": key, "saved": saved.get(key), "now": now.get(key)}
            for key in sorted(set(saved) | set(now)) if canonical_json(saved.get(key)) != canonical_json(now.get(key))]
