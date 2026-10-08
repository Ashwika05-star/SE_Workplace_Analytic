"""Benchmark Comparison (Phase 11): live survey responses vs the IBM benchmark, item by item.

These are TWO SEPARATE SAMPLES. They are placed side by side only to compare them; they are never
pooled into one analysis sample (rule 5). Each test asks: do the two samples' answers differ?
"""
from __future__ import annotations

import pandas as pd

from .common import rate
from .insights import CAUSATION_NOTE, check_language, fmt_num, fmt_signed, p_phrase
from .statistical_analysis import StatisticalAnalysis
from .variables import BINARY, ROLE_CONTEXT, WELLBEING_ITEMS, Variable, get
from .visualization import Visualization

FACTORS = (*WELLBEING_ITEMS, "overtime")
SAMPLE = Variable("sample", "Sample", BINARY, ROLE_CONTEXT, "sample", categories=(0, 1),
                  scale_labels={1: "Live survey", 0: "IBM benchmark"})
REASON_ITEM = ("Two separate samples are compared on an ordered 1–4 scale, so the Mann-Whitney U test is used "
               "(no normal distribution assumed).")
REASON_OVERTIME = "Two separate samples are compared on a yes/no answer, so a 2×2 chi-square (or Fisher) test is used."
SEPARATE_NOTE = ("This compares two separate samples — this organisation's live survey responses and the IBM HR "
                 "benchmark dataset (synthetic). They are shown side by side and tested against each other, but never "
                 "merged into one sample.")


def _distribution(series: pd.Series, variable: Variable) -> list:
    values = series.dropna().astype(int)
    levels = (0, 1) if variable.level == BINARY else (1, 2, 3, 4)
    return [{"value": v, "label": variable.value_label(v), "count": int((values == v).sum()),
             "percent": rate(int((values == v).sum()), int(len(values)))} for v in levels]


def compare_with_benchmark(survey: pd.DataFrame, historical: pd.DataFrame, settings: dict) -> dict:
    alpha, method = settings["alpha"], settings["correction_method"]
    min_sample, min_group = int(settings["min_sample_size"]), int(settings["min_group_size"])
    stats, viz = StatisticalAnalysis(alpha, method, min_group), Visualization()
    n_survey, n_hist = int(len(survey)), int(len(historical))
    hide_survey = n_survey < min_group
    result = {"n_survey": n_survey, "n_historical": n_hist, "settings": settings, "notes": [SEPARATE_NOTE],
              "factors": [], "tests": [], "charts": [], "inferential": False}
    if hide_survey:
        result["notes"].append(f"Insufficient responses: fewer than {min_group} survey responses, so survey results are "
                               "hidden to protect anonymity.")
    for name in FACTORS:
        variable = get(name)
        survey_dist = None if hide_survey else _distribution(survey[name], variable)
        hist_dist = _distribution(historical[name], variable)
        entry = {"name": name, "label": variable.label, "survey": survey_dist, "historical": hist_dist,
                 "survey_mean": None if hide_survey or survey[name].dropna().empty else round(float(survey[name].mean()), 3),
                 "historical_mean": None if historical[name].dropna().empty else round(float(historical[name].mean()), 3)}
        result["factors"].append(entry)
        if not hide_survey:
            x = [d["label"] for d in hist_dist]
            result["charts"].append({
                "id": f"benchmark-{name}", "title": f"{variable.label}: % of each sample",
                "figure": viz.generate_graph("grouped_bar", {
                    "x": x, "series": [{"name": f"Live survey (n = {n_survey})", "y": [d["percent"] for d in survey_dist]},
                                       {"name": f"IBM benchmark (n = {n_hist})", "y": [d["percent"] for d in hist_dist]}],
                    "y_title": "% of sample"})})
    if n_survey < min_sample:
        result["notes"].append(f"Inferential tests not performed: survey sample size (n = {n_survey}) is below the "
                               f"configured minimum of {min_sample}.")
    elif n_hist == 0:
        result["notes"].append("Inferential tests not performed: there is no active IBM benchmark dataset.")
    else:
        for name in FACTORS:
            variable = get(name)
            frame = pd.concat([pd.DataFrame({name: survey[name], "sample": 1}),
                               pd.DataFrame({name: historical[name], "sample": 0})], ignore_index=True)
            test = (stats.test_significance(frame, variable, SAMPLE, test="mann_whitney", reason=REASON_ITEM)
                    if variable.level != BINARY else stats.test_significance(frame, variable, SAMPLE, reason=REASON_OVERTIME))
            result["tests"].append(test)
        stats.apply_family_correction(result["tests"])
        result["inferential"] = True
    result["insights"] = _insights(result) + [CAUSATION_NOTE]
    return result


def _insights(result: dict) -> list:
    sentences = []
    by_name = {f["name"]: f for f in result["factors"]}
    for t in result["tests"]:
        factor = by_name[t["x"]]
        label = factor["label"]
        if t["status"] != "ok":
            sentences.append(f"{label}: not tested ({t['message']}).")
            continue
        detail = (f"{t['test_label']}, {t['effect_size_name']} = {fmt_signed(t['effect_size'])} ({t['effect_label']}), "
                  f"{p_phrase('adjusted p', t['adjusted_p'])}")
        if t["x"] == "overtime":
            survey_yes, hist_yes = factor["survey"][1]["percent"], factor["historical"][1]["percent"]
            comparison = f"{label}: {survey_yes:.1f}% of survey respondents vs {hist_yes:.1f}% of the IBM benchmark"
        else:
            comparison = (f"{label}: mean {fmt_num(factor['survey_mean'])} in the live survey vs "
                          f"{fmt_num(factor['historical_mean'])} in the IBM benchmark")
        verdict = ("the two samples differ significantly" if t["significant"]
                   else "no statistically significant difference between the samples")
        sentences.append(check_language(f"{comparison} — {verdict} ({detail})."))
    return sentences
