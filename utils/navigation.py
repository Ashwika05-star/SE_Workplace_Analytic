"""Sidebar navigation per role (display data only): groups of (endpoint, label, icon, prefix).

The sidebar template renders this list, and the breadcrumb is derived from the active item, so
templates contain no navigation logic. Only built features appear here (CLAUDE.md rule 2).
"""
from __future__ import annotations

from typing import Optional

HELP = ("Help", [("help.methodology", "Methodology & help", "bi-question-circle", "help.")])

NAVIGATION = {
    "employee": [
        ("My workspace", [
            ("employee.dashboard", "Dashboard", "bi-house", None),
            ("employee.survey", "Well-being survey", "bi-clipboard-heart", None),
            ("employee.performance", "My performance", "bi-graph-up-arrow", None),
            ("employee.feedback", "Feedback to HR", "bi-chat-left-text", None),
        ]),
        HELP,
    ],
    "hr": [
        ("Overview", [("hr.dashboard", "Dashboard", "bi-speedometer2", None)]),
        ("Research", [
            ("hr.analysis_index", "Analyses", "bi-bar-chart-line", "hr.analysis"),
            ("hr.questions", "Research questions", "bi-lightbulb", "hr.question"),
            ("hr.benchmark", "Benchmark comparison", "bi-arrow-left-right", None),
            ("hr.hotspots", "Well-being hotspots", "bi-grid-3x3-gap", None),
            ("hr.reports", "Reports", "bi-file-earmark-pdf", "hr.report"),
        ]),
        ("People", [
            ("hr.employees", "Employees", "bi-people", "hr.employee"),
            ("hr.feedback", "Feedback inbox", "bi-inbox", "hr.feedback"),
        ]),
        ("Data", [("hr.datasets", "Datasets", "bi-database", "hr.dataset")]),
        HELP,
    ],
    "admin": [
        ("Overview", [("admin.dashboard", "Dashboard", "bi-speedometer2", None)]),
        ("Administration", [
            ("admin.users", "Users", "bi-person-gear", "admin.user"),
            ("admin.departments", "Departments", "bi-diagram-3", "admin.department"),
            ("admin.settings", "Settings", "bi-sliders", None),
            ("admin.backups", "Backup & restore", "bi-cloud-arrow-down", "admin.backup"),
            ("admin.repository", "Data repository", "bi-hdd-stack", "admin.dataset"),
        ]),
        HELP,
    ],
}
HOME = {"employee": "employee.dashboard", "hr": "hr.dashboard", "admin": "admin.dashboard"}


def navigation_for(role: Optional[str], endpoint: Optional[str]) -> dict:
    """Groups with an `active` flag per item, plus the active group/item for the breadcrumb."""
    endpoint = endpoint or ""
    groups, active = [], None
    for title, items in NAVIGATION.get(role, []):
        entries = []
        for target, label, icon, prefix in items:
            is_active = endpoint == target or bool(prefix and endpoint.startswith(prefix))
            entries.append({"endpoint": target, "label": label, "icon": icon, "active": is_active})
            if is_active and active is None:
                active = {"group": title, "label": label, "endpoint": target}
        groups.append({"title": title, "items": entries})
    return {"groups": groups, "active": active, "home": HOME.get(role)}
