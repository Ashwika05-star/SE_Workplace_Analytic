"""Rule-based insight sentences (CLAUDE.md Section 9.7).

Every sentence is a fixed template filled with computed values — no AI, no free text.
The wording always describes ASSOCIATION, never causation; `check_language` enforces
that and a test runs it over every generated sentence.
"""
from __future__ import annotations

import re
from typing import Optional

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


def describe_test_result(result: dict) -> str:
    """One sentence per tested pair: significant, not significant, or not tested."""
    x, y = result["x_label"], result["y_label"]
    if result["status"] != "ok":
        return check_language(f"{x} and {y} were not tested: {result['message']}.")
    stat = f"{result['statistic_name']} = {fmt_num(result['statistic'])}" if result["statistic"] is not None else ""
    test = result["test_label"]
    n = result["n"]
    if result["significant"]:
        strength = result["effect_label"]
        direction = f" {result['direction']}" if result.get("direction") else ""
        detail = f"{test}: {stat}, " if stat else f"{test}, "
        sentence = (f"{x} showed a {strength}{direction} association with {y} "
                    f"({detail}{p_phrase('adjusted p', result['adjusted_p'])}, n = {n})")
        if strength == "negligible":
            sentence += ", although the effect size is negligible"
        return check_language(sentence + ".")
    return check_language(f"No statistically significant association was found between {x} and {y} "
                          f"({test}, {p_phrase('adjusted p', result['adjusted_p'])}, n = {n}).")


def group_comparison_sentence(result: dict, outcome_group_names: tuple = ("group 1", "group 0")) -> Optional[str]:
    """Descriptive comparison of the two groups in a Mann-Whitney test (medians and means)."""
    if result.get("test") != "mann_whitney" or len(result.get("groups", [])) != 2:
        return None
    g1, g0 = result["groups"]
    if g1["n"] == 0 or g0["n"] == 0:
        return None
    variable = result["x_label"] if result.get("value_variable") == result["x"] else result["y_label"]
    return check_language(
        f"{variable}: median {fmt_num(g1['median'], 1)} (mean {fmt_num(g1['mean'])}, n = {g1['n']}) for "
        f"{outcome_group_names[0]} vs median {fmt_num(g0['median'], 1)} (mean {fmt_num(g0['mean'])}, n = {g0['n']}) "
        f"for {outcome_group_names[1]}.")


def group_rate_sentence(variable_label: str, level_label: str, rate: Optional[float], n: int,
                        outcome: str = "attrition") -> str:
    if rate is None:
        return check_language(f"Employees with {variable_label} = {level_label}: insufficient responses to report "
                              f"an {outcome} rate.")
    return check_language(f"Employees with {variable_label} = {level_label} had an observed {outcome} rate of "
                          f"{rate:.1f}% (n = {n}).")


def ranking_sentence(results: list, outcome_label: str) -> Optional[str]:
    """Answer 'which factors relate most strongly to Y?': sort by absolute effect size and
    show significance alongside (significance alone would favour large samples)."""
    tested = [r for r in results if r["status"] == "ok" and r["effect_size"] is not None]
    if not tested:
        return None
    ranked = sorted(tested, key=lambda r: abs(r["effect_size"]), reverse=True)
    parts = []
    for r in ranked:
        factor = r["x_label"] if r["y_label"] == outcome_label else r["y_label"]
        flag = "significant" if r["significant"] else "not significant"
        parts.append(f"{factor} (|{r['effect_size_name']}| = {abs(r['effect_size']):.2f}, {flag})")
    return check_language(f"Ranked by absolute effect size, the factors most strongly related to {outcome_label} "
                          f"were: " + "; ".join(parts) + ".")


def finalize(sentences: list) -> list:
    """Drop empty entries, check every sentence, and always end with the causation note."""
    cleaned = [check_language(s) for s in sentences if s]
    return cleaned + [CAUSATION_NOTE]
