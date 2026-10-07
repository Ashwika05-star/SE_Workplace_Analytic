"""DashboardController. Phase 1 provides only the employee profile; KPIs come in later phases."""
from __future__ import annotations

from models import User


class DashboardController:
    def employee_dashboard(self, user: User) -> dict:
        """Data for the employee's own dashboard — only their own record, never anyone else's."""
        return {"user": user, "employee": user.employee}
