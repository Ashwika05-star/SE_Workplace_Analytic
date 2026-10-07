from __future__ import annotations

from datetime import date, datetime
from typing import Optional, Union


def now() -> datetime:
    """Local time for timestamps. Single helper so every model stamps times the same way."""
    return datetime.now()


def iso(value: Optional[Union[date, datetime]]) -> Optional[str]:
    """Dates/times as ISO-8601 strings, so `to_dict()` output is plain JSON-ready data."""
    return value.isoformat(timespec="seconds") if isinstance(value, datetime) else (
        value.isoformat() if isinstance(value, date) else None
    )
