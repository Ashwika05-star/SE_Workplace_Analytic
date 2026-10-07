"""DashboardController. Returns plain dicts; KPIs are added in later phases."""
from __future__ import annotations

from typing import Optional

from app_core.extensions import db
from models import User


class DashboardController:
    def employee_dashboard(self, user_id: int) -> Optional[dict]:
        """Data for the employee's own dashboard — only their own record, never anyone else's."""
        user = db.session.get(User, user_id)
        if user is None:
            return None
        return {"user": user.to_dict(), "employee": user.employee.to_dict() if user.employee else None}
