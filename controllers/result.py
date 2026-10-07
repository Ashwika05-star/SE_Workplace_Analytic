"""Common return type for controller actions."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional


@dataclass
class ActionResult:
    """Outcome of a controller action: the route flashes `message` and decides where to go.

    Returning a result (instead of raising or flashing inside the controller) keeps
    controllers free of Flask UI code, so they can also be called from tests and scripts.
    """

    success: bool
    message: str
    data: Optional[Any] = None
