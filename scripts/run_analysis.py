"""Run every analysis on the active historical dataset, print the results and export CSV
tables for the research paper to research_outputs/.

Usage (from the project root):
    python scripts/run_analysis.py                 # print + write CSVs
    python scripts/run_analysis.py --markdown FILE # also write a Markdown summary

Nothing is saved to the database: this is a read-only research export.
"""
from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from analysis import ANALYSIS_CLASSES  # noqa: E402
from analysis.insights import describe_test_result, fmt_p  # noqa: E402
from app_core import create_app  # noqa: E402
from controllers.analysis_controller import AnalysisController, analysis_settings  # noqa: E402

OUTPUT_DIR = ROOT / "research_outputs"
TEST_COLUMNS = ["x_label", "y_label", "test_label", "purpose", "n", "statistic_name", "statistic", "p_value", "adjusted_p",
                "significant", "effect_size_name", "effect_size", "effect_label", "direction", "status", "message"]


def run_all() -> tuple[dict, dict]:
    controller = AnalysisController()
    df, meta = controller.prepare_analysis_data("historical")
    if meta["dataset_id"] is None:
        raise SystemExit("No active dataset. Import the IBM CSV in the app (HR > Datasets) and set it active.")
    settings = dict(analysis_settings(), data_source="historical")
    return {name: cls().run(df, settings) for name, cls in ANALYSIS_CLASSES.items()}, meta


def export_csvs(results: dict) -> list:
    OUTPUT_DIR.mkdir(exist_ok=True)
    written = []

    def save(frame: pd.DataFrame, name: str):
        path = OUTPUT_DIR / name
        frame.to_csv(path, index=False)
        written.append(path)

    for name, result in results.items():
        if result["tests"]:
            save(pd.DataFrame(result["tests"])[TEST_COLUMNS], f"{name}_tests.csv")
    for name in ("attrition", "performance"):
        rankings = results[name].get("rankings") or {}
        rows = [dict(group=group, rank=i, **{k: r[k] for k in ("label", "effect_size_name", "abs_effect",
                                                                 "effect_label", "adjusted_p", "significant")})
                for group in ("wellbeing", "context") for i, r in enumerate(rankings.get(group, []), start=1)]
        if rows:
            save(pd.DataFrame(rows), f"{name}_rankings.csv")
    if results["performance"].get("supplementary"):
        save(pd.DataFrame(results["performance"]["supplementary"])[TEST_COLUMNS], "performance_supplementary_spearman.csv")
    wb = results["wellbeing"]["metrics"]
    save(pd.DataFrame([{k: d.get(k) for k in ("label", "n", "missing", "mean", "median", "sd", "min", "max")}
                       for d in wb["items"] + [wb["wbi"]]]), "wellbeing_descriptives.csv")
    rates = [{"factor": r["label"], "level": lv["label"], "n": lv["n"], "left": lv["left"], "attrition_rate": lv["rate"]}
             for r in results["attrition"]["metrics"]["rates_by_level"] for lv in r["levels"]]
    save(pd.DataFrame(rates), "attrition_rates_by_level.csv")
    matrix = results["correlation"]["metrics"]["matrix"]
    save(pd.DataFrame(matrix["rho"], columns=matrix["labels"]).assign(variable=matrix["labels"])
         .set_index("variable").reset_index(), "correlation_matrix_rho.csv")
    depts = [{"department": r["department"], "n": r["n"], "wbi_mean": r.get("wbi_mean"),
              "performance_mean": r.get("performance_mean"), "attrition_rate": r.get("attrition_rate"),
              "overtime_percent": r.get("overtime_percent"), **(r.get("item_means") or {})}
             for r in results["department"]["metrics"]["departments"]]
    save(pd.DataFrame(depts), "department_comparison.csv")
    return written


def print_results(results: dict, meta: dict) -> None:
    print(f"Dataset: {meta['dataset_name']} (id {meta['dataset_id']})")
    for name, result in results.items():
        print(f"\n=== {result['title']} (n = {result['n']}) ===")
        for note in result["notes"]:
            print(f"  note: {note}")
        for test in result["tests"]:
            print(f"  {test['x_label']} × {test['y_label']}: {test['test_label']}, "
                  f"{test['statistic_name']} = {_n(test['statistic'])}, p = {fmt_p(test['p_value'])}, "
                  f"adj p = {fmt_p(test['adjusted_p'])}, {test['effect_size_name']} = {_n(test['effect_size'])} "
                  f"({test['effect_label']})")
        for sentence in result["insights"]:
            print(f"  • {sentence}")


def markdown_report(results: dict, meta: dict) -> str:
    att = results["attrition"]["metrics"]["attrition"]
    alpha = results["wellbeing"]["metrics"]["cronbach_alpha"]
    settings = results["attrition"]["settings"]
    lines = [
        "# Phase 4 research results — IBM HR dataset",
        "",
        f"Generated {datetime.now():%Y-%m-%d %H:%M} by `scripts/run_analysis.py` from the active dataset "
        f"**{meta['dataset_name']}** (synthetic IBM HR benchmark data). Significance level α = {settings['alpha']}, "
        f"correction = {settings['correction_method']}, one correction family per analysis.",
        "",
        "## Headline figures",
        "",
        f"- **Attrition rate:** {att['rate']:.1f}% ({att['left']} of {att['n']} employees left).",
        f"- **Cronbach's alpha (five well-being items):** {alpha['alpha']:.3f} (n = {alpha['n']}) — "
        + ("acceptable (≥ 0.7)." if alpha["acceptable"] else
           "below 0.7, so the Well-Being Index is a descriptive summary only; tests use individual factors."),
        "",
    ]
    for name in ("performance", "attrition"):
        result = results[name]
        lines += [f"## {result['title']} — every test", ""]
        lines += [f"> {note}" for note in result["notes"]] + ([""] if result["notes"] else [])
        lines += ["| Factor | Outcome | Test | Statistic | Raw p | Adjusted p | Effect size | Label | n | Generated insight |",
                  "|---|---|---|---|---|---|---|---|---|---|"]
        for t in result["tests"]:
            lines.append(f"| {t['x_label']} | {t['y_label']} | {t['test_label']} | "
                         f"{t['statistic_name']} = {_n(t['statistic'])} | {fmt_p(t['p_value'])} | "
                         f"{fmt_p(t['adjusted_p'])} | {t['effect_size_name']} = {_n(t['effect_size'])} | "
                         f"{t['effect_label']} | {t['n']} | {describe_test_result(t)} |")
        for key, title in (("wellbeing", "well-being factors (five survey items and OverTime)"),
                           ("context", "context variables")):
            ranked = (result.get("rankings") or {}).get(key) or []
            if ranked:
                lines += ["", f"**Ranked by absolute effect size — {title}**", "",
                          "| Rank | Factor | Effect size | Label | Adjusted p | Significant |", "|---|---|---|---|---|---|"]
                lines += [f"| {i} | {r['label']} | |{r['effect_size_name']}| = {_n(r['abs_effect'])} | {r['effect_label']} | "
                          f"{fmt_p(r['adjusted_p'])} | {'yes' if r['significant'] else 'no'} |"
                          for i, r in enumerate(ranked, start=1)]
        if result.get("supplementary"):
            lines += ["", "**Supplementary statistic — not part of the correction family** (with a two-value rating, "
                      "Spearman ρ carries the same information as the Mann-Whitney test)", "",
                      "| Factor | Spearman ρ | Raw p | Label | n |", "|---|---|---|---|---|"]
            lines += [f"| {t['x_label']} | {_n(t['effect_size'])} | {fmt_p(t['p_value'])} | {t['effect_label']} | {t['n']} |"
                      for t in result["supplementary"]]
        lines += ["", "**All generated insights for this analysis**", ""] + [f"- {s}" for s in result["insights"]] + [""]
    lines += ["## Other analyses (insights)", ""]
    for name in ("wellbeing", "correlation", "department"):
        lines += [f"### {results[name]['title']}", ""] + [f"- {s}" for s in results[name]["insights"]] + [""]
    return "\n".join(lines)


def _n(value):
    return "n/a" if value is None else f"{value:.3f}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--markdown", type=Path, help="also write a Markdown summary to this file")
    args = parser.parse_args()
    app = create_app()
    with app.app_context():
        results, meta = run_all()
    print_results(results, meta)
    written = export_csvs(results)
    print("\nCSV tables written:\n" + "\n".join(f"  {p.relative_to(ROOT)}" for p in written))
    if args.markdown:
        args.markdown.parent.mkdir(parents=True, exist_ok=True)
        args.markdown.write_text(markdown_report(results, meta))
        print(f"Markdown summary written: {args.markdown}")


if __name__ == "__main__":
    main()
