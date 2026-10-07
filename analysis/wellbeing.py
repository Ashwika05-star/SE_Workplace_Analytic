"""WellBeingAnalysis — descriptives of the five items, overtime %, WBI and Cronbach's alpha."""
from __future__ import annotations

from .base import Analysis
from .common import WBI_VARIABLE, present_items, rate, wellbeing_index
from .insights import fmt_num
from .variables import get


class WellBeingAnalysis(Analysis):
    analysis_type = "wellbeing"
    title = "Well-being analysis"

    def calculate_metrics(self) -> dict:
        df = self.df
        items = present_items(df)
        metrics = {"items": [self.stats.generate_descriptive_statistics(df[i], get(i)) for i in items]}
        if self.has("overtime"):
            overtime = df["overtime"].dropna()
            metrics["overtime"] = {"n": int(len(overtime)), "yes": int(overtime.sum()),
                                   "percent_yes": rate(int(overtime.sum()), int(len(overtime)))}
        wbi = wellbeing_index(df)
        metrics["wbi"] = self.stats.generate_descriptive_statistics(wbi, WBI_VARIABLE)
        metrics["cronbach_alpha"] = self.stats.cronbach_alpha(df[items]) if len(items) >= 2 else None
        return metrics

    def extra_notes(self, result: dict) -> list:
        alpha = result["metrics"].get("cronbach_alpha")
        notes = ["OverTime is not part of the Well-Being Index; it is reported separately."]
        if alpha and not alpha["acceptable"]:
            notes.append(f"Cronbach's alpha for the five items is {alpha['alpha']:.2f} (below 0.7): the items are not "
                         "internally consistent, so the WBI is a descriptive summary only and inferential tests "
                         "are reported per individual factor.")
        return notes

    def build_charts(self, result: dict) -> list:
        items = result["metrics"]["items"]
        if not items:
            return []
        series = [{"name": item["label"], "y": [f["percent"] for f in item["frequencies"]]} for item in items]
        charts = [self.chart("wellbeing-distribution", "Response distribution of the five well-being items (%)",
                             "grouped_bar", {"x": ["1", "2", "3", "4"], "series": series,
                                             "x_title": "Response level (1 = lowest, 4 = highest)",
                                             "y_title": "% of respondents", "y_range": [0, 100]})]
        wbi = wellbeing_index(self.df).dropna()
        if len(wbi):
            edges = [1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0001]
            labels = ["1.0–1.5", "1.5–2.0", "2.0–2.5", "2.5–3.0", "3.0–3.5", "3.5–4.0"]
            counts = [int(((wbi >= lo) & (wbi < hi)).sum()) for lo, hi in zip(edges[:-1], edges[1:])]
            charts.append(self.chart("wbi-distribution", "Well-Being Index distribution", "bar",
                                     {"x": labels, "y": counts, "x_title": "WBI (mean of five items)",
                                      "y_title": "Employees"}))
        return charts

    def generate_insights(self, result: dict) -> list:
        metrics = result["metrics"]
        sentences = []
        items = [i for i in metrics["items"] if i.get("mean") is not None]
        if items:
            top = max(items, key=lambda i: i["mean"])
            low = min(items, key=lambda i: i["mean"])
            sentences.append(f"The highest-rated well-being item was {top['label']} (mean {fmt_num(top['mean'])}); "
                             f"the lowest was {low['label']} (mean {fmt_num(low['mean'])}), on a 1–4 scale.")
        if metrics.get("overtime"):
            sentences.append(f"{metrics['overtime']['percent_yes']:.1f}% of employees reported working overtime "
                             f"(n = {metrics['overtime']['n']}).")
        wbi = metrics.get("wbi", {})
        if wbi.get("mean") is not None:
            sentences.append(f"The mean Well-Being Index was {fmt_num(wbi['mean'])} (SD {fmt_num(wbi.get('sd'))}, "
                             f"n = {wbi['n']} employees who answered all five items).")
        alpha = metrics.get("cronbach_alpha")
        if alpha:
            verdict = "acceptable internal consistency" if alpha["acceptable"] else \
                "low internal consistency, so the WBI is reported as a descriptive summary only"
            sentences.append(f"Cronbach's alpha for the five items was {alpha['alpha']:.2f} ({verdict}).")
        return sentences
