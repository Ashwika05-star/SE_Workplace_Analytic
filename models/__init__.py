"""Entity classes from the class diagram. Importing this package registers every table."""
from .analysis_result import AnalysisResult
from .backup_record import BackupRecord
from .dataset import EmployeeDataset, EmployeeRecord
from .department import Department
from .employee import Employee
from .performance_review import PerformanceReview
from .report import Report
from .survey import WELLBEING_ITEMS, EmployeeFeedback, WellBeingSurvey
from .system_setting import SystemSetting
from .user import ROLE_ADMIN, ROLE_EMPLOYEE, ROLE_HR, ROLES, User

__all__ = [
    "AnalysisResult",
    "BackupRecord",
    "Department",
    "Employee",
    "EmployeeDataset",
    "EmployeeFeedback",
    "EmployeeRecord",
    "PerformanceReview",
    "Report",
    "ROLES",
    "ROLE_ADMIN",
    "ROLE_EMPLOYEE",
    "ROLE_HR",
    "SystemSetting",
    "User",
    "WELLBEING_ITEMS",
    "WellBeingSurvey",
]
