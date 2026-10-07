"""PerformanceAnalysis — well-being factors, YearsAtCompany and TrainingTimesLastYear vs PerformanceRating."""
from __future__ import annotations

from .base import Analysis
from .insights import describe_test_result, fmt_num, p_phrase, ranking_sentence
from .variables import BINARY, ROLE_PERFORMANCE, WELLBEING_ITEMS, Variable, get

PREDICTORS = (*WELLBEING_ITEMS, "overtime", "years_at_company", "training_times_last_year")


class PerformanceAnalysis(Analysis):
    analysis_type = "performance"
    title = "Performance analysis"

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
            # Two rating values only: treat as two groups (Mann-Whitney) and also report Spearman.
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
                    results.append(self.stats.test_significance(df, variable, rating, test="spearman"))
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
                         "(Mann-Whitney U) and Spearman's ρ is also reported; weak associations are expected.")
        elif len(ratings) < 2:
            notes.append("PerformanceRating has fewer than two distinct values, so no relationship can be tested.")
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
        sentences += [describe_test_result(r) for r in result["tests"]]
        ranking = ranking_sentence([r for r in result["tests"] if r["test"] != "spearman"]
                                   if len(result["metrics"]["distinct_ratings"]) == 2 else result["tests"],
                                   result["tests"][0]["y_label"] if result["tests"] else "")
        if ranking:
            sentences.append(ranking)
        check = result["metrics"].get("validation_check")
        if check and check["status"] == "ok":
            sentences.append(f"Validation check: PercentSalaryHike and PerformanceRating had Spearman ρ = "
                             f"{fmt_num(check['effect_size'])} ({p_phrase('p', check['p_value'])}, n = {check['n']}), "
                             "showing whether higher ratings went with larger salary increases.")
        return sentences
