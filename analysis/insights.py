"""Rule-based insight sentences (CLAUDE.md Section 9.7).

Every sentence is a fixed template filled with computed values — no AI, no free text.
The wording always describes ASSOCIATION, never causation; `check_language` enforces
that and a test runs it over every generated sentence.
"""
from __future__ import annotations

import re
from typing import Optional

from .variables import REGISTRY, ROLE_WELLBEING

CAUSATION_NOTE = "These results describe associations in the selected data and do not establish causation."

# Words/phrases that would claim causation (rule 3). Matched as whole words, case-insensitive.
FORBIDDEN_PATTERNS = [r"\bcause\b", r"\bcauses\b", r"\bcaused\b", r"\bleads? to\b", r"\bresults? in\b",
                      r"\bdrives?\b", r"\bimpacts?\b", r"\beffect of\b"]
_FORBIDDEN = re.compile("|".join(FORBIDDEN_PATTERNS), re.IGNORECASE)


def check_language(text: str) -> str:
    """Raise if a sentence contains causal wording; returns the text unchanged otherwise."""
    match = _FORBIDDEN.search(text)
    if match:
        raise ValueError(f"Causal wording '{match.group(0)}' is not allowed in insights: {text}")
    return text


def fmt_p(p: Optional[float]) -> str:
    if p is None:
        return "n/a"
    return "< 0.001" if p < 0.001 else f"{p:.3f}"


def p_phrase(name: str, p: Optional[float]) -> str:
    """'adjusted p = 0.034' or 'adjusted p < 0.001' (never 'p = < 0.001')."""
    if p is None:
        return f"{name} = n/a"
    return f"{name} < 0.001" if p < 0.001 else f"{name} = {p:.3f}"


def fmt_num(value: Optional[float], digits: int = 2) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def fmt_signed(value: Optional[float], digits: int = 2) -> str:
    """Signed number with a typographic minus sign, e.g. −0.16."""
    return "n/a" if value is None else f"{value:.{digits}f}".replace("-", "\u2212")


def describe_test_result(result: dict) -> str:
    """One sentence per tested pair: significant, not significant, or not tested.

    Significant results always state the effect size, so a 'significant' result with a tiny
    effect is never presented as important.
    """
    x, y = result["x_label"], result["y_label"]
    if result["status"] != "ok":
        return check_language(f"{x} and {y} were not tested: {result['message']}.")
    test = result["test_label"]
    n = result["n"]
    if result["significant"]:
        stat = f"{result['statistic_name']} = {fmt_num(result['statistic'])}, " if result["statistic"] is not None else ""
        effect = f"{result['effect_size_name']} = {fmt_signed(result['effect_size'])}, " \
            if result.get("effect_size") is not None else ""
        details = f"({test}: {stat}{effect}{p_phrase('adjusted p', result['adjusted_p'])}, n = {n})"
        if result["effect_label"] == "negligible":
            return check_language(f"{x} showed a statistically significant but negligible association with {y} "
                                  f"{details}.")
        direction = f" {result['direction']}" if result.get("direction") else ""
        return check_language(f"{x} showed a {result['effect_label']}{direction} association with {y} {details}.")
    return check_language(f"No statistically significant association was found between {x} and {y} "
                          f"({test}, {p_phrase('adjusted p', result['adjusted_p'])}, n = {n}).")


def describe_group_difference(result: dict, group1: str, group0: str) -> str:
    """Plain-language direction for a significant Mann-Whitney result, with the effect size, e.g.
    'Employees who left reported lower Job Satisfaction than those who stayed (Mann-Whitney U,
    rank-biserial r = −0.16, small, adjusted p < 0.001, n = 1470).'
    Rank-biserial r > 0 means higher values in group 1 (the coded-1 group, e.g. 'Left').
    Any other result falls back to describe_test_result."""
    if result.get("test") != "mann_whitney" or result["status"] != "ok" or not result["significant"] \
            or not result.get("effect_size"):
        return describe_test_result(result)
    value_name = result.get("value_variable")
    label = result["x_label"] if value_name == result["x"] else result["y_label"]
    variable = REGISTRY.get(value_name)
    verb = "reported" if variable is not None and variable.role == ROLE_WELLBEING else "had"
    comparison = "higher" if result["effect_size"] > 0 else "lower"
    return check_language(
        f"{group1} {verb} {comparison} {label} than {group0} (Mann-Whitney U, rank-biserial r = "
        f"{fmt_signed(result['effect_size'])}, {result['effect_label']}, "
        f"{p_phrase('adjusted p', result['adjusted_p'])}, n = {result['n']}).")


def group_rate_sentence(variable_label: str, level_label: str, rate: Optional[float], n: int,
                        outcome: str = "attrition") -> str:
    if rate is None:
        return check_language(f"Employees with {variable_label} = {level_label}: insufficient responses to report "
                              f"an {outcome} rate.")
    return check_language(f"Employees with {variable_label} = {level_label} had an observed {outcome} rate of "
                          f"{rate:.1f}% (n = {n}).")


RANKING_GROUPS = (("wellbeing", "well-being factors (the five survey items and OverTime)"),
                  ("context", "context variables"))
RANKING_NOTE = ("Rankings compare absolute effect sizes from different tests (rank-biserial r, φ); they show relative "
                "strength within each group, not a formal comparison between factors.")


def build_rankings(tests: list, outcome: str) -> dict:
    """'Which factors relate most strongly to the outcome?' — rank by absolute effect size, with
    significance shown alongside, separately for the well-being factors and the context
    variables. Only each factor's primary test is ranked (not supplementary or level-difference
    chi-square tests), so every factor appears once."""
    groups = {"wellbeing": [], "context": []}
    for t in tests:
        if t["status"] != "ok" or t.get("effect_size") is None or t.get("purpose") in ("any_level_difference",):
            continue
        factor = t["x"] if t["y"] == outcome else t["y"]
        label = t["x_label"] if factor == t["x"] else t["y_label"]
        variable = REGISTRY.get(factor)
        group = "wellbeing" if variable is not None and variable.role == ROLE_WELLBEING else "context"
        groups[group].append({"factor": factor, "label": label, "test_label": t["test_label"],
                              "effect_size_name": t["effect_size_name"], "effect_size": t["effect_size"],
                              "abs_effect": abs(t["effect_size"]), "effect_label": t["effect_label"],
                              "adjusted_p": t["adjusted_p"], "significant": t["significant"]})
    for rows in groups.values():
        rows.sort(key=lambda r: r["abs_effect"], reverse=True)
    return groups


def ranking_sentence(rows: list, outcome_label: str, group_title: str) -> Optional[str]:
    if not rows:
        return None
    parts = [f"{r['label']} (|{r['effect_size_name']}| = {r['abs_effect']:.2f}, "
             f"{'significant' if r['significant'] else 'not significant'})" for r in rows]
    return check_language(f"Among the {group_title}, ranked by absolute effect size, the associations with "
                          f"{outcome_label} were: " + "; ".join(parts) + ".")


def ranking_sentences(rankings: dict, outcome_label: str) -> list:
    return [s for key, title in RANKING_GROUPS if (s := ranking_sentence(rankings.get(key, []), outcome_label, title))]


def finalize(sentences: list) -> list:
    """Drop empty entries, check every sentence, and always end with the causation note."""
    cleaned = [check_language(s) for s in sentences if s]
    return cleaned + [CAUSATION_NOTE]
