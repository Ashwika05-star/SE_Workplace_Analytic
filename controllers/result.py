"""Common return type for controller actions."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Optional


@dataclass
class ActionResult:
    """Outcome of a controller action: the route flashes `message` (HTML) or returns
    `to_dict()` (JSON) and decides where to go.

    `data` is always plain Python data (dict/list/None), never an ORM object or HTML,
    so the same controller method can serve the Bootstrap UI and the JSON API.
    """

    success: bool
    message: str
    data: Optional[Any] = None

    def to_dict(self) -> dict:
        return asdict(self)
