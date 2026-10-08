"""Research Question Wizard (Phase 11): predefined plain-English questions, each answered with the
same statistics engine (select_test, family correction, effect sizes) and explained step by step.

QuestionAnalysis is an Analysis subclass (template method), saved with analysis_type 'question'.
"""
from __future__ import annotations

from dataclasses import dataclass

from .attrition import ITEM_TEST_REASON
from .base import Analysis
from .common import rate
from .insights import check_language, describe_group_difference, describe_test_result, fmt_signed, p_phrase
from .variables import BINARY, CONTINUOUS, NOMINAL, ORDINAL, ROLE_PERFORMANCE, WELLBEING_ITEMS, Variable, get

THEMES = ("Well-being and attrition", "Well-being and performance", "Department differences", "Overtime")


@dataclass(frozen=True)
class Question:
    id: str
    theme: str
    text: str
    x: str  # the grouping / explanatory variable (always discrete)
    y: str  # the outcome

    def to_dict(self) -> dict:
        return {"id": self.id, "theme": self.theme, "text": self.text, "x": self.x, "y": self.y,
                "x_label": get(self.x).label, "y_label": get(self.y).label}


QUESTIONS = [
    Question("q01", THEMES[0], "Do employees who left report different job satisfaction from those who stayed?",
             "job_satisfaction", "attrition"),
    Question("q02", THEMES[0], "Is satisfaction with the work environment related to whether employees leave?",
             "environment_satisfaction", "attrition"),
    Question("q03", THEMES[0], "Is work-life balance related to whether employees leave?", "work_life_balance", "attrition"),
    Question("q04", THEMES[0], "Is job involvement related to whether employees leave?", "job_involvement", "attrition"),
    Question("q05", THEMES[0], "Are working relationships related to whether employees leave?",
             "relationship_satisfaction", "attrition"),
    Question("q06", THEMES[3], "Is working overtime associated with leaving the organisation?", "overtime", "attrition"),
    Question("q07", THEMES[1], "Is job satisfaction related to performance ratings?", "job_satisfaction",
             "performance_rating"),
    Question("q08", THEMES[1], "Is work-life balance related to performance ratings?", "work_life_balance",
             "performance_rating"),
    Question("q09", THEMES[3], "Do employees who work overtime receive different performance ratings?", "overtime",
             "performance_rating"),
    Question("q10", THEMES[2], "Do attrition rates differ between departments?", "department_name", "attrition"),
    Question("q11", THEMES[2], "Does the share of employees working overtime differ between departments?",
             "department_name", "overtime"),
    Question("q12", THEMES[3], "Do employees who work overtime report a different work-life balance?", "overtime",
             "work_life_balance"),
]
QUESTIONS_BY_ID = {q.id: q for q in QUESTIONS}

LEVEL_TEXT = {BINARY: "binary (two categories)", ORDINAL: "ordinal (ordered rating scale)",
              NOMINAL: "nominal (unordered categories)", CONTINUOUS: "continuous (numeric)"}
ROLE_TEXT = {"wellbeing_predictor": "well-being factor", "outcome_performance": "outcome (performance)",
             "outcome_attrition": "outcome (attrition)", "context": "context variable",
             "validation_only": "validation only"}
GROUP_NAMES = {"attrition": ("Employees who left", "those who stayed"),
               "overtime": ("Employees who work overtime", "those who do not")}


def list_questions() -> list:
    return [q.to_dict() for q in QUESTIONS]


class QuestionAnalysis(Analysis):
    analysis_type = "question"
    title = "Research question"

    def run(self, df, settings=None) -> dict:
        question_id = (settings or {}).get("question_id")
        if question_id not in QUESTIONS_BY_ID:
            raise ValueError(f"Unknown research question: {question_id}")
        self.question = QUESTIONS_BY_ID[question_id]
        self.x, self.y = get(self.question.x), get(self.question.y)
        self.group_names = None  # set for two-value performance ratings
        result = super().run(df, settings)
        result["question"] = self.question.to_dict()
        result["answer"] = self._answer(result)
        result["what_this_does_not_mean"] = self._not_mean(result)
        result["insights"] = [check_language(result["answer"]),
                              check_language(result["what_this_does_not_mean"])] + result["insights"]
        return result

    # ---------------------------------------------------------- template steps
    def _ratings(self) -> list:
        if self.y.name != "performance_rating" or not self.has("performance_rating"):
            return []
        return sorted(int(v) for v in self.df["performance_rating"].dropna().unique())

    def calculate_metrics(self) -> dict:
        x, y = self.x, self.y
        metrics = {
            "variables": [{"name": v.name, "label": v.label, "level": v.level, "level_text": LEVEL_TEXT[v.level],
                           "role_text": ROLE_TEXT.get(v.role, v.role)} for v in (x, y)],
            "descriptives": [self.stats.generate_descriptive_statistics(self.df[v.name], v)
                             for v in (x, y) if v.name in self.df.columns],
            "distinct_ratings": self._ratings(),
            "groups": [],
            "outcome_measure": f"% {y.value_label(1)}" if y.level == BINARY else f"mean {y.label}",
        }
        if x.name in self.df.columns and y.name in self.df.columns:
            minimum = int(self.settings["min_group_size"])
            for value, group in self.df.dropna(subset=[x.name, y.name]).groupby(x.name):
                n = int(len(group))
                hidden = self.hide_small_groups() and n < minimum
                outcome = None
                if not hidden:
                    values = group[y.name].astype(float)
                    outcome = rate(int(values.sum()), n) if y.level == BINARY else round(float(values.mean()), 3)
                metrics["groups"].append({"value": value if isinstance(value, str) else int(value),
                                          "label": x.value_label(value), "n": n, "outcome": outcome, "hidden": hidden})
        return metrics

    def analyze_relationships(self) -> list:
        x, y, df = self.x, self.y, self.df
        if x.name not in df.columns or y.name not in df.columns:
            return []
        ratings = self._ratings()
        if y.name == "performance_rating" and len(ratings) == 2:
            # Same rule as the performance analysis: a two-value rating is treated as two groups.
            df = df.copy()
            df["performance_high"] = (df["performance_rating"] == ratings[1]).astype("Int64").where(
                df["performance_rating"].notna())
            high = Variable("performance_high", f"Performance Rating ({ratings[1]} vs {ratings[0]})", BINARY,
                            ROLE_PERFORMANCE, "PerformanceRating", categories=(0, 1),
                            scale_labels={0: f"rating {ratings[0]}", 1: f"rating {ratings[1]}"})
            self.group_names = (f"Employees rated {ratings[1]}", f"those rated {ratings[0]}")
            return [self.stats.test_significance(df, x, high)]
        if y.name == "performance_rating" and len(ratings) < 2:
            return []
        if y.name == "attrition" and x.name in WELLBEING_ITEMS:
            # Section 9.3: both an ordered-trend test and an any-level-difference test, one family.
            trend = self.stats.test_significance(df, x, y, test="mann_whitney", reason=ITEM_TEST_REASON)
            trend["purpose"] = "ordered_trend"
            levels = self.stats.test_significance(df, x, y, test="chi_square", reason=ITEM_TEST_REASON)
            levels.update(purpose="any_level_difference",
                          test_label="Chi-square test of independence (levels × Attrition)")
            return [trend, levels]
        return [self.stats.test_significance(df, x, y)]

    def extra_notes(self, result: dict) -> list:
        notes = []
        if result["tests"]:
            notes.append("The tests for this one question form their own correction family, so adjusted p-values can "
                         "differ slightly from the full analysis, which corrects across all of its tests together.")
        ratings = result["metrics"].get("distinct_ratings", [])
        if len(ratings) == 2:
            notes.append(f"PerformanceRating has only two distinct values ({ratings[0]} and {ratings[1]}) in this data, "
                         "so it has very limited variance; the two rating groups are compared.")
        elif self.y.name == "performance_rating" and len(ratings) < 2:
            notes.append("PerformanceRating has fewer than two distinct values here, so the question cannot be tested.")
        return notes

    def build_charts(self, result: dict) -> list:
        groups = [g for g in result["metrics"]["groups"] if not g["hidden"]]
        if not groups:
            return []
        measure = result["metrics"]["outcome_measure"]
        return [self.chart("question-groups", f"{self.y.label} by {self.x.label} ({measure})", "bar",
                           {"x": [g["label"] for g in groups], "y": [g["outcome"] for g in groups],
                            "x_title": self.x.label, "y_title": measure})]

    def generate_insights(self, result: dict) -> list:
        group1, group0 = self._group_names()
        return [describe_group_difference(t, group1, group0) for t in result["tests"]]

    # ---------------------------------------------------------------- wording
    def _group_names(self) -> tuple:
        if getattr(self, "group_names", None):
            return self.group_names
        binary = self.y if self.y.level == BINARY else self.x
        return GROUP_NAMES.get(binary.name, ("Group 1", "group 0"))

    def _answer(self, result: dict) -> str:
        if result["n"] == 0:
            return "This question cannot be answered: no records match the selected data source and filters."
        if not result["inferential"]:
            return (f"Not enough data to answer: the sample size (n = {result['n']}) is below the configured minimum of "
                    f"{self.settings['min_sample_size']}.")
        if not result["tests"]:
            return "This question cannot be tested with the selected data."
        primary = result["tests"][0]
        if primary["status"] != "ok":
            return f"Not enough data to answer: {primary['message']}."
        group1, group0 = self._group_names()
        answer = (f"Yes, in this data. {describe_group_difference(primary, group1, group0)}" if primary["significant"]
                  else f"The data do not show a clear relationship. {describe_test_result(primary)}")
        if len(result["tests"]) > 1 and result["tests"][1]["status"] == "ok":
            second = result["tests"][1]
            verdict = "also significant" if second["significant"] else "not significant"
            answer += (f" The chi-square test across all {self.x.label} levels was {verdict} "
                       f"({second['effect_size_name']} = {fmt_signed(second['effect_size'])}, "
                       f"{p_phrase('adjusted p', second['adjusted_p'])}).")
        return answer

    def _not_mean(self, result: dict) -> str:
        x, y = self.x.label, self.y.label
        parts = [f"This is an association in the selected data only. It does not show that {x} is the reason for "
                 f"differences in {y}, or that changing {x} would change {y}; other factors (such as job level, pay or "
                 "tenure) may explain the pattern."]
        primary = result["tests"][0] if result["tests"] else None
        if primary and primary["status"] == "ok" and not primary["significant"]:
            parts.append("Not finding a significant association does not prove that there is none; the data may be "
                         "too limited to detect it.")
        if len(result["metrics"].get("distinct_ratings", [])) == 2:
            parts.append("PerformanceRating has only two values here, so it can show only very coarse differences in "
                         "performance.")
        if self.settings.get("data_source") == "historical":
            parts.append("The IBM HR dataset is synthetic benchmark data, not records of a real organisation.")
        return " ".join(parts)


__all__ = ["QUESTIONS", "QUESTIONS_BY_ID", "Question", "QuestionAnalysis", "list_questions"]
