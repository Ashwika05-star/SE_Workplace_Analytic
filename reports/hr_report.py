"""HR analysis report (Section 12): title page, methodology, descriptive tables, test results,
charts, insights and limitations — built from a saved AnalysisResult (plain dict)."""
from __future__ import annotations

from analysis.insights import fmt_p

from .pdf_builder import PageBreak, Paragraph, Spacer, build_pdf, cm, esc, key_values, png, styles, table
from .static_charts import render_chart


def _n(value, digits=2):
    return "—" if value is None else (f"{value:.{digits}f}" if isinstance(value, float) else str(value))


def descriptive_tables(result: dict) -> list:
    """Per analysis type, the descriptive tables as {title, header, rows} (plain data)."""
    m, kind = result.get("metrics", {}), result.get("analysis_type")
    desc_header = ["Variable", "n", "Missing", "Mean", "Median", "SD", "Min", "Max"]

    def desc_rows(rows):
        return [[d["label"], d["n"], d["missing"], _n(d.get("mean")), _n(d.get("median")), _n(d.get("sd")),
                 _n(d.get("min"), 0), _n(d.get("max"), 0)] for d in rows]

    tables = []
    if kind == "wellbeing" and m:
        tables.append({"title": "Well-being items and WBI", "header": desc_header,
                       "rows": desc_rows(m["items"] + [m["wbi"]])})
        alpha = m.get("cronbach_alpha")
        extra = [["Cronbach's alpha (5 items)", _n(alpha["alpha"], 3) if alpha else "—"]]
        if m.get("overtime"):
            extra.append(["Working overtime", f"{m['overtime']['percent_yes']}% (n = {m['overtime']['n']})"])
        tables.append({"title": "Reliability and overtime", "header": ["Measure", "Value"], "rows": extra})
    elif kind == "performance" and m.get("performance_rating"):
        tables.append({"title": "Performance rating distribution", "header": ["Rating", "Employees", "%"],
                       "rows": [[f["label"], f["count"], f["percent"]] for f in m["performance_rating"]["frequencies"]]})
        tables.append({"title": "Predictors", "header": desc_header, "rows": desc_rows(m["predictor_descriptives"])})
    elif kind == "attrition" and m:
        a = m["attrition"]
        tables.append({"title": "Attrition", "header": ["Employees", "Left", "Stayed", "Rate (%)"],
                       "rows": [[a["n"], a["left"], a["stayed"], a["rate"]]]})
        tables.append({"title": "Attrition rate by level", "header": ["Factor", "Level", "n", "Left", "Rate (%)"],
                       "rows": [[r["label"], lv["label"], lv["n"], lv["left"] if not lv["hidden"] else "hidden",
                                 lv["rate"] if not lv["hidden"] else "insufficient responses"]
                                for r in m["rates_by_level"] for lv in r["levels"]]})
        strat = result.get("stratified")
        if strat and strat.get("tests"):
            tables.append({"title": f"Stratified: {strat['label']} × Attrition within each Job Level "
                                    "(separate correction family)",
                           "header": ["Job level", "Test", "Statistic", "Raw p", "Adjusted p", "Effect size", "n"],
                           "rows": [[t["level"], t["test_label"],
                                     f"{t['statistic_name']} = {_n(t['statistic'])}" if t["status"] == "ok" else t["message"],
                                     fmt_p(t["p_value"]), fmt_p(t["adjusted_p"]),
                                     f"{t['effect_size_name']} = {_n(t['effect_size'])}" if t["status"] == "ok" else "—",
                                     t["n"]] for t in strat["tests"]]})
    elif kind == "question" and m:
        tables.append({"title": "Step by step", "header": ["Step", "Content"],
                       "rows": [["Question", result["question"]["text"]],
                                ["Variables", "; ".join(f"{v['label']}: {v['level_text']}, {v['role_text']}"
                                                        for v in m["variables"])],
                                ["Test chosen and why", "; ".join(f"{t['test_label']} — {t['reason']}"
                                                                  for t in result.get("tests", [])) or "No test run"],
                                ["Plain-language answer", result.get("answer", "")],
                                ["What this does not mean", result.get("what_this_does_not_mean", "")]]})
        if m.get("groups"):
            tables.append({"title": "Outcome by group", "header": ["Group", "n", m["outcome_measure"]],
                           "rows": [[g["label"], g["n"], "insufficient responses" if g["hidden"] else _n(g["outcome"])]
                                    for g in m["groups"]]})
    elif kind == "correlation" and m:
        tables.append({"title": "Variables in the matrix", "header": desc_header, "rows": desc_rows(m["descriptives"])})
    elif kind == "department" and m:
        tables.append({"title": "Department profile",
                       "header": ["Department", "n", "Mean WBI", "Mean performance", "Attrition (%)", "Overtime (%)"],
                       "rows": [[d["department"], d["n"]] + (["insufficient responses"] * 4 if d["hidden"] else
                                [_n(d.get("wbi_mean")), _n(d.get("performance_mean")), _n(d.get("attrition_rate"), 1),
                                 _n(d.get("overtime_percent"), 1)]) for d in m["departments"]]})
    for key, title in (("wellbeing", "well-being factors (five survey items and OverTime)"),
                       ("context", "context variables")):
        rows = (result.get("rankings") or {}).get(key) or []
        if rows:
            tables.append({"title": f"Ranked by absolute effect size: {title}",
                           "header": ["Rank", "Factor", "Effect size", "Label", "Adjusted p", "Significant"],
                           "rows": [[i, r["label"], f"|{r['effect_size_name']}| = {_n(r['abs_effect'])}", r["effect_label"],
                                     fmt_p(r["adjusted_p"]), "yes" if r["significant"] else "no"]
                                    for i, r in enumerate(rows, start=1)]})
    if result.get("supplementary"):
        tables.append({"title": "Supplementary statistic — not part of the correction family (Spearman ρ with "
                                "the two-value performance rating)",
                       "header": ["Factor", "Spearman ρ", "Raw p", "Label", "n"],
                       "rows": [[t["x_label"], _n(t["effect_size"]), fmt_p(t["p_value"]), t["effect_label"], t["n"]]
                                for t in result["supplementary"]]})
    return tables


def results_table_rows(tests: list) -> list:
    rows = []
    for t in tests:
        if t["status"] != "ok":
            rows.append([f"{t['x_label']} × {t['y_label']}", t["test_label"], "—", "—", "—", "—", t["message"]])
            continue
        rows.append([f"{t['x_label']} × {t['y_label']}", t["test_label"],
                     f"{t['statistic_name']} = {_n(t['statistic'])}", fmt_p(t["p_value"]), fmt_p(t["adjusted_p"]),
                     f"{t['effect_size_name']} = {_n(t['effect_size'])}",
                     f"{t['effect_label']}{' (significant)' if t['significant'] else ''}"])
    return rows


def build_hr_report(content: dict) -> bytes:
    st = styles()
    story = [Spacer(1, 5 * cm), Paragraph(esc(content["organization"]), st["subtitle"]), Spacer(1, 0.4 * cm),
             Paragraph(esc(content["title"]), st["title"]), Spacer(1, 0.4 * cm),
             Paragraph(esc(content["data_source_label"]), st["subtitle"]), Spacer(1, 1.2 * cm),
             Paragraph(esc(content["generated"]), st["subtitle"]), PageBreak()]

    story += [Paragraph("Methodology", st["h1"]), key_values(content["methodology"]), Spacer(1, 0.3 * cm)]
    for note in content["notes"]:
        story.append(Paragraph(esc(note), st["note"]))

    if content["tables"]:
        story.append(Paragraph("Descriptive statistics", st["h1"]))
        for t in content["tables"]:
            story += [Paragraph(esc(t["title"]), st["h2"]), table(t["rows"], t["header"]), Spacer(1, 0.3 * cm)]

    if content["test_rows"]:
        story += [Paragraph("Statistical test results", st["h1"]),
                  Paragraph("Significance is decided on the adjusted p-value (one correction family per analysis).",
                            st["small"]),
                  table(content["test_rows"], ["Variables", "Test", "Statistic", "Raw p", "Adjusted p", "Effect size",
                                               "Label"],
                        col_widths=[3.6 * cm, 3.0 * cm, 2.4 * cm, 1.5 * cm, 1.7 * cm, 2.4 * cm, 2.4 * cm])]

    if content["charts"]:
        story.append(Paragraph("Charts", st["h1"]))
        for chart in content["charts"]:
            story += [Paragraph(f"{esc(chart['title'])} — source: {esc(content['data_source_label'])}, "
                                f"n = {content['n']}", st["h2"]), png(render_chart(chart)), Spacer(1, 0.2 * cm)]

    story.append(Paragraph("Insights", st["h1"]))
    story += [Paragraph(f"• {esc(s)}", st["body"]) for s in content["insights"][:-1]]
    if content["insights"]:
        story.append(Paragraph(esc(content["insights"][-1]), st["note"]))

    story.append(Paragraph("Limitations", st["h1"]))
    story += [Paragraph(f"• {esc(s)}", st["body"]) for s in content["limitations"]]
    return build_pdf(story, content["title"], f"{content['organization']} · {content['title']}")
