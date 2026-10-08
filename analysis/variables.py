"""Variable registry (CLAUDE.md Section 8).

One place that says, for every variable: its measurement level, valid values, role in the
research question and display labels. The statistics engine chooses tests from `level`, so
the choice of test is driven by the data's type, not hard-coded per analysis.

`name` is the DataFrame column (snake_case, as stored in `employee_records`);
`source_name` is the original IBM column name.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

BINARY, NOMINAL, ORDINAL, CONTINUOUS = "binary", "nominal", "ordinal", "continuous"

ROLE_WELLBEING = "wellbeing_predictor"
ROLE_PERFORMANCE = "outcome_performance"
ROLE_ATTRITION = "outcome_attrition"
ROLE_CONTEXT = "context"
ROLE_VALIDATION = "validation_only"

SATISFACTION_LABELS = {1: "Low", 2: "Medium", 3: "High", 4: "Very High"}
WORK_LIFE_LABELS = {1: "Bad", 2: "Good", 3: "Better", 4: "Best"}
YES_NO_LABELS = {0: "No", 1: "Yes"}


@dataclass(frozen=True)
class Variable:
    name: str
    label: str
    level: str
    role: str
    source_name: str
    valid_range: Optional[tuple] = None
    categories: Optional[tuple] = None
    scale_labels: dict = field(default_factory=dict)

    def value_label(self, value) -> str:
        """Readable label for one value, e.g. JobSatisfaction 4 -> '4 (Very High)'."""
        try:
            key = int(value)
        except (TypeError, ValueError):
            return str(value)
        if self.level == BINARY:
            return self.scale_labels.get(key, str(value))
        label = self.scale_labels.get(key)
        return f"{key} ({label})" if label else str(key)

    def to_dict(self) -> dict:
        return {"name": self.name, "label": self.label, "level": self.level, "role": self.role,
                "source_name": self.source_name, "valid_range": self.valid_range,
                "categories": self.categories, "scale_labels": self.scale_labels}


def _item(name, label, source, labels=SATISFACTION_LABELS):
    return Variable(name, label, ORDINAL, ROLE_WELLBEING, source, (1, 4), scale_labels=dict(labels))


REGISTRY = {v.name: v for v in [
    # Well-being predictors
    _item("environment_satisfaction", "Environment Satisfaction", "EnvironmentSatisfaction"),
    _item("job_satisfaction", "Job Satisfaction", "JobSatisfaction"),
    _item("relationship_satisfaction", "Relationship Satisfaction", "RelationshipSatisfaction"),
    _item("work_life_balance", "Work-Life Balance", "WorkLifeBalance", WORK_LIFE_LABELS),
    _item("job_involvement", "Job Involvement", "JobInvolvement"),
    Variable("overtime", "OverTime", BINARY, ROLE_WELLBEING, "OverTime", categories=(0, 1),
             scale_labels=dict(YES_NO_LABELS)),
    # Outcomes
    Variable("performance_rating", "Performance Rating", ORDINAL, ROLE_PERFORMANCE, "PerformanceRating", (1, 4),
             scale_labels={1: "Low", 2: "Good", 3: "Excellent", 4: "Outstanding"}),
    Variable("attrition", "Attrition", BINARY, ROLE_ATTRITION, "Attrition", categories=(0, 1),
             scale_labels={0: "Stayed", 1: "Left"}),
    # Context / confounders
    Variable("years_at_company", "Years at Company", CONTINUOUS, ROLE_CONTEXT, "YearsAtCompany", (0, None)),
    Variable("distance_from_home", "Distance from Home", CONTINUOUS, ROLE_CONTEXT, "DistanceFromHome", (0, None)),
    Variable("training_times_last_year", "Training Times Last Year", CONTINUOUS, ROLE_CONTEXT,
             "TrainingTimesLastYear", (0, None)),
    Variable("age", "Age", CONTINUOUS, ROLE_CONTEXT, "Age", (18, 70)),
    Variable("monthly_income", "Monthly Income", CONTINUOUS, ROLE_CONTEXT, "MonthlyIncome", (1, None)),
    Variable("total_working_years", "Total Working Years", CONTINUOUS, ROLE_CONTEXT, "TotalWorkingYears", (0, None)),
    Variable("job_level", "Job Level", ORDINAL, ROLE_CONTEXT, "JobLevel", (1, 5)),
    Variable("department_name", "Department", NOMINAL, ROLE_CONTEXT, "Department"),
    Variable("gender", "Gender", NOMINAL, ROLE_CONTEXT, "Gender", categories=("Male", "Female")),
    Variable("marital_status", "Marital Status", NOMINAL, ROLE_CONTEXT, "MaritalStatus",
             categories=("Single", "Married", "Divorced")),
    Variable("business_travel", "Business Travel", NOMINAL, ROLE_CONTEXT, "BusinessTravel",
             categories=("Travel_Rarely", "Travel_Frequently", "Non-Travel")),
    # Validation only — never treated as a predictor of performance
    Variable("percent_salary_hike", "Percent Salary Hike", CONTINUOUS, ROLE_VALIDATION, "PercentSalaryHike", (0, None)),
]}

WELLBEING_ITEMS = ("environment_satisfaction", "job_satisfaction", "relationship_satisfaction",
                   "work_life_balance", "job_involvement")


def get(name: str) -> Variable:
    return REGISTRY[name]


def label(name: str) -> str:
    return REGISTRY[name].label if name in REGISTRY else name.replace("_", " ").title()

# The live survey asks exactly the five 1–4 items plus overtime, with the same scale labels as the
# IBM data, so the two sources are comparable (Section 8). Defined in code: not editable.
SURVEY_QUESTIONS = {
    "environment_satisfaction": "How satisfied are you with your work environment?",
    "job_satisfaction": "How satisfied are you with your job?",
    "relationship_satisfaction": "How satisfied are you with your working relationships?",
    "work_life_balance": "How would you rate your work-life balance?",
    "job_involvement": "How involved do you feel in your job?",
}
OVERTIME_QUESTION = "Do you regularly work overtime?"
