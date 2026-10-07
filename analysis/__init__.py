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

# Shown on the analysis menu; descriptions say what each analysis measures (not what it will find).
ANALYSIS_DESCRIPTIONS = {
    "wellbeing": "Descriptive statistics and distributions of the five well-being items, overtime, "
                 "the Well-Being Index and Cronbach's alpha.",
    "performance": "Each well-being factor, Years at Company and Training Times compared with the performance "
                   "rating, plus a salary-hike validation check.",
    "attrition": "Attrition count and rate; stayed vs left comparison for each well-being factor, OverTime, "
                 "Years at Company and Distance from Home; attrition rate per level.",
    "correlation": "Spearman correlation matrix of the well-being items, performance rating and numeric context "
                   "variables, with corrected p-values.",
    "department": "Per-department profile (well-being, WBI, performance, attrition, overtime) and a chi-square "
                  "test of Department × Attrition.",
}

__all__ = ["ANALYSIS_DESCRIPTIONS", "ANALYSIS_CLASSES", "Analysis", "AttritionAnalysis", "CorrelationAnalysis", "DepartmentComparison",
           "PerformanceAnalysis", "StatisticalAnalysis", "Visualization", "WellBeingAnalysis"]
