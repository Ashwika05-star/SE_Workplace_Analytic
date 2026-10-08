"""PerformanceAnalysis — well-being factors, YearsAtCompany and TrainingTimesLastYear vs PerformanceRating."""
from __future__ import annotations

from .base import Analysis
from .insights import (
    RANKING_NOTE,
    build_rankings,
    check_language,
    describe_group_difference,
    fmt_num,
    fmt_signed,
    p_phrase,
    ranking_sentences,
)
from .variables import BINARY, ROLE_PERFORMANCE, WELLBEING_ITEMS, Variable, get

PREDICTORS = (*WELLBEING_ITEMS, "overtime", "years_at_company", "training_times_last_year")


class PerformanceAnalysis(Analysis):
    analysis_type = "performance"
    title = "Performance analysis"

    def run(self, df, settings=None) -> dict:
        """Template-method run, plus — when the rating has exactly two values — Spearman ρ as a
        SUPPLEMENTARY statistic outside the correction family. With a two-value outcome Spearman
        carries the same information as the Mann-Whitney test, so counting both in the family
        would double-count each factor and make the correction stricter for no reason."""
        result = super().run(df, settings)
        ratings = result["metrics"].get("distinct_ratings", [])
        if len(ratings) == 2 and result["inferential"]:
            rating = get("performance_rating")
            supplementary = []
            for p in self._predictors():
                if get(p).level == BINARY:
                    continue
                row = self.stats.test_significance(self.df, get(p), rating, test="spearman")
                row.update({"purpose": "supplementary", "adjusted_p": None, "significant": None})
                supplementary.append(row)
            result["supplementary"] = supplementary
            if supplementary:
                parts = [f"{r['x_label']} ρ = {fmt_signed(r['effect_size'])} (raw {p_phrase('p', r['p_value'])})"
                         for r in supplementary if r["status"] == "ok"]
                sentence = check_language(
                    "Supplementary statistic, not part of the correction family (with a two-value rating it carries "
                    "the same information as the Mann-Whitney test): Spearman ρ with Performance Rating — "
                    + "; ".join(parts) + ".")
                result["insights"] = result["insights"][:-1] + [sentence] + result["insights"][-1:]
        return result

    def build_rankings(self, result: dict) -> dict:
        outcome = "performance_high" if len(result["metrics"]["distinct_ratings"]) == 2 else "performance_rating"
        return build_rankings(result["tests"], outcome)

    def _predictors(self) -> list:
        return [p for p in PREDICTORS if self.has(p)]

    def _distinct_ratings(self) -> list:
        return sorted(int(v) for v in self.df["performance_rating"].dropna().unique()) if self.has("performance_rating") else []

    def calculate_metrics(self) -> dict:
        ratings = self._distinct_ratings()
        metrics = {"distinct_ratings": ratings, "predictors": self._predictors()}
        if self.has("performance_rating"):
            metrics["performance_rating"] = self.stats.generate_descriptive_statistics(
                self.df["performance_rating"], get("performance_rating"))
        metrics["predictor_descriptives"] = [
            self.stats.generate_descriptive_statistics(self.df[p], get(p)) for p in self._predictors()]
        if len(ratings) == 2:
            low, high = ratings
            metrics["group_means"] = [
                {"variable": p, "label": get(p).label,
                 "means": {str(r): (None if self.df.loc[self.df["performance_rating"] == r, p].dropna().empty
                                    else round(float(self.df.loc[self.df["performance_rating"] == r, p].mean()), 3))
                           for r in ratings}}
                for p in self._predictors()]
        if self.has("percent_salary_hike") and len(ratings) >= 2 and len(self.df) >= int(self.settings["min_sample_size"]):
            # Validation check only: confirms the rating behaves as expected (higher rating, higher raise).
            check = self.stats.test_significance(self.df, get("percent_salary_hike"), get("performance_rating"),
                                                 test="spearman")
            check = self.stats.apply_family_correction([check])[0]
            metrics["validation_check"] = check
        return metrics

    def analyze_relationships(self) -> list:
        ratings = self._distinct_ratings()
        if len(ratings) < 2:
            return []
        rating = get("performance_rating")
        results = []
        if len(ratings) == 2:
            # Two rating values only: treat as two groups. Mann-Whitney (or chi-square for OverTime) is the
            # test in the correction family; Spearman is added in run() as a supplementary statistic.
            df = self.df.copy()
            df["performance_high"] = (df["performance_rating"] == ratings[1]).astype("Int64").where(
                df["performance_rating"].notna())
            high = Variable("performance_high", f"Performance Rating ({ratings[1]} vs {ratings[0]})", BINARY,
                            ROLE_PERFORMANCE, "PerformanceRating",
                            categories=(0, 1), scale_labels={0: f"rating {ratings[0]}", 1: f"rating {ratings[1]}"})
            for p in self._predictors():
                variable = get(p)
                if variable.level == BINARY:
                    results.append(self.stats.test_significance(df, variable, high))
                else:
                    results.append(self.stats.test_significance(df, variable, high, test="mann_whitney"))
            return results
        for p in self._predictors():
            results.append(self.stats.test_significance(self.df, get(p), rating))
        return results

    def extra_notes(self, result: dict) -> list:
        ratings = result["metrics"]["distinct_ratings"]
        notes = []
        if len(ratings) == 2:
            notes.append(f"PerformanceRating has only two distinct values ({ratings[0]} and {ratings[1]}) in this data, "
                         "so it has very limited variance. Each factor is compared between the two rating groups "
                         "(Mann-Whitney U, in the correction family). Spearman's ρ is shown only as a supplementary "
                         "statistic outside the family, because with a two-value outcome it carries the same "
                         "information. Weak associations are expected.")
        elif len(ratings) < 2:
            notes.append("PerformanceRating has fewer than two distinct values, so no relationship can be tested.")
        if result["tests"]:
            notes.append(RANKING_NOTE)
        if result["metrics"].get("validation_check"):
            notes.append("PercentSalaryHike is used only as a validation check of the rating (it is not treated as a "
                         "predictor of performance) and is kept out of the correction family.")
        return notes

    def build_charts(self, result: dict) -> list:
        charts = []
        dist = result["metrics"].get("performance_rating")
        if dist and dist.get("frequencies"):
            freqs = [f for f in dist["frequencies"] if f["count"] > 0] or dist["frequencies"]
            charts.append(self.chart("performance-distribution", "Performance rating distribution", "bar",
                                     {"x": [f["label"] for f in freqs], "y": [f["count"] for f in freqs],
                                      "x_title": "Performance rating", "y_title": "Employees"}))
        group_means = result["metrics"].get("group_means")
        if group_means:
            items = [g for g in group_means if g["variable"] in WELLBEING_ITEMS]
            ratings = [str(r) for r in result["metrics"]["distinct_ratings"]]
            charts.append(self.chart("performance-item-means", "Mean well-being item score by performance rating",
                                     "grouped_bar",
                                     {"x": [g["label"] for g in items],
                                      "series": [{"name": f"Rating {r}", "y": [g["means"][r] for g in items]} for r in ratings],
                                      "x_title": "", "y_title": "Mean score (1–4)", "y_range": [0, 4]}))
        return charts

    def generate_insights(self, result: dict) -> list:
        sentences = []
        dist = result["metrics"].get("performance_rating")
        if dist and dist.get("frequencies"):
            parts = [f"{f['label']}: {f['count']} ({f['percent']:.1f}%)" for f in dist["frequencies"] if f["count"]]
            sentences.append("Performance rating distribution — " + "; ".join(parts) + ".")
        ratings = result["metrics"]["distinct_ratings"]
        if len(ratings) == 2:
            higher, lower = f"Employees rated {ratings[1]}", f"those rated {ratings[0]}"
        else:
            higher, lower = "Employees with the higher rating", "those with the lower rating"
        sentences += [describe_group_difference(r, higher, lower) for r in result["tests"]]
        outcome_label = result["tests"][0]["y_label"] if result["tests"] else "Performance Rating"
        sentences += ranking_sentences(result.get("rankings", {}), outcome_label)
        check = result["metrics"].get("validation_check")
        if check and check["status"] == "ok":
            sentences.append(f"Validation check: PercentSalaryHike and PerformanceRating had Spearman ρ = "
                             f"{fmt_num(check['effect_size'])} ({p_phrase('p', check['p_value'])}, n = {check['n']}), "
                             "showing whether higher ratings went with larger salary increases.")
        return sentences
