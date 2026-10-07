"""Analysis layer: pure Python classes that take a pandas DataFrame and return dicts.

Must not import Flask or SQLAlchemy (CLAUDE.md Section 4), so everything here can be
unit-tested and used from scripts/run_analysis.py.
"""
from .attrition import AttritionAnalysis
from .base import Analysis
from .correlation import CorrelationAnalysis
from .department import DepartmentComparison
from .performance import PerformanceAnalysis
from .statistical_analysis import StatisticalAnalysis
from .visualization import Visualization
from .wellbeing import WellBeingAnalysis

ANALYSIS_CLASSES = {
    "wellbeing": WellBeingAnalysis,
    "performance": PerformanceAnalysis,
    "attrition": AttritionAnalysis,
    "correlation": CorrelationAnalysis,
    "department": DepartmentComparison,
}

__all__ = ["ANALYSIS_CLASSES", "Analysis", "AttritionAnalysis", "CorrelationAnalysis", "DepartmentComparison",
           "PerformanceAnalysis", "StatisticalAnalysis", "Visualization", "WellBeingAnalysis"]
