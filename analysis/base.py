"""Analysis — abstract base class using the Template Method pattern (class diagram).

`run(df, settings)` fixes the order of the steps for every analysis:
    calculate_metrics()  ->  analyze_relationships()  ->  (one correction family)  ->  generate_insights()
Subclasses only fill in the steps. This mirrors DFD Level 2: 4.3 Perform Analysis
(descriptives), 4.4 Statistical Analysis (tests + correction), 4.5 Generate Insights.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import pandas as pd

from .insights import finalize
from .statistical_analysis import StatisticalAnalysis
from .visualization import Visualization

DEFAULT_SETTINGS = {"alpha": 0.05, "correction_method": "benjamini_hochberg", "min_sample_size": 30,
                    "min_group_size": 5, "data_source": "historical"}
SOURCE_LABELS = {"historical": "Historical dataset (IBM HR, synthetic benchmark data)",
                 "survey": "Live survey data"}


class Analysis(ABC):
    analysis_type: str = ""
    title: str = ""

    def run(self, df: pd.DataFrame, settings: dict = None) -> dict:
        """Template method: the same fixed sequence for every analysis type."""
        self.settings = {**DEFAULT_SETTINGS, **(settings or {})}
        self.stats = StatisticalAnalysis(self.settings["alpha"], self.settings["correction_method"],
                                         self.settings["min_group_size"])
        self.viz = Visualization()
        self.df = df.copy()
        n = int(len(self.df))
        result = {
            "analysis_type": self.analysis_type,
            "title": self.title,
            "data_source": self.settings["data_source"],
            "data_source_label": SOURCE_LABELS.get(self.settings["data_source"], self.settings["data_source"]),
            "n": n,
            "settings": {k: self.settings[k] for k in ("alpha", "correction_method", "min_sample_size",
                                                       "min_group_size")},
            "notes": [],
            "metrics": {},
            "tests": [],
            "charts": [],
            "inferential": False,
        }
        if n == 0:
            result["notes"].append("No records match the selected data source and filters.")
            result["insights"] = finalize(["No data was available for this analysis."])
            return result

        result["metrics"] = self.calculate_metrics()
        if n < int(self.settings["min_sample_size"]):
            result["notes"].append(
                f"Inferential tests not performed: sample size (n = {n}) is below the configured minimum "
                f"of {self.settings['min_sample_size']}.")
        else:
            result["tests"] = self.stats.apply_family_correction(self.analyze_relationships())
            result["inferential"] = True
            rankings = self.build_rankings(result)
            if rankings is not None:
                result["rankings"] = rankings
        result["notes"].extend(self.extra_notes(result))
        result["charts"] = self.build_charts(result)
        result["insights"] = finalize(self.generate_insights(result))
        return result

    # ---- steps the subclasses implement ----------------------------------
    @abstractmethod
    def calculate_metrics(self) -> dict:
        """Descriptive statistics (DFD 4.3)."""

    def analyze_relationships(self) -> list:
        """Hypothesis tests (DFD 4.4). Descriptive-only analyses return no tests."""
        return []

    @abstractmethod
    def generate_insights(self, result: dict) -> list:
        """Rule-based sentences (DFD 4.5)."""

    def build_rankings(self, result: dict):
        """Optional: rank factors by absolute effect size (attrition, performance)."""
        return None

    def build_charts(self, result: dict) -> list:
        return []

    def extra_notes(self, result: dict) -> list:
        return []

    # ---- helpers shared by subclasses ------------------------------------
    def has(self, column: str) -> bool:
        return column in self.df.columns and self.df[column].notna().any()

    def chart(self, chart_id: str, title: str, chart_type: str, data: dict) -> dict:
        return {"id": chart_id, "title": title, "chart_type": chart_type, "data": data,
                "figure": self.viz.generate_graph(chart_type, data)}

    def hide_small_groups(self) -> bool:
        """Live survey aggregates for groups below min_group_size are hidden (privacy, 9.6)."""
        return self.settings["data_source"] == "survey"
