"""Employee personal report (Section 12): profile, survey history, WBI, performance reviews."""
from __future__ import annotations

from .pdf_builder import Paragraph, Spacer, build_pdf, cm, esc, key_values, styles, table


def build_employee_report(content: dict) -> bytes:
    st = styles()
    e = content["employee"]
    story = [Paragraph(esc(content["organization"]), st["subtitle"]),
             Paragraph("Personal well-being and performance report", st["title"]),
             Paragraph(esc(f"{e['full_name']} ({e['employee_code']})"), st["subtitle"]),
             Paragraph(esc(content["generated"]), st["small"]), Spacer(1, 0.6 * cm),
             Paragraph("Profile", st["h1"]),
             key_values([("Employee code", e["employee_code"]), ("Name", e["full_name"]),
                         ("Department", e["department_name"]), ("Job role", e["job_role"]),
                         ("Job level", e["job_level"]), ("Date joined", e["date_joined"]),
                         ("Status", e["employment_status"].capitalize())])]

    story.append(Paragraph("Well-being survey history", st["h1"]))
    if content["surveys"]:
        latest = content["surveys"][-1]
        story.append(Paragraph(f"Latest Well-Being Index ({esc(latest['survey_period'])}): "
                               f"<b>{latest['wellbeing_index']:.2f}</b> on a 1–4 scale (mean of the five items).",
                               st["body"]))
        story.append(Spacer(1, 0.2 * cm))
        rows = [[s["survey_period"], s["environment_satisfaction"], s["job_satisfaction"],
                 s["relationship_satisfaction"], s["work_life_balance"], s["job_involvement"],
                 "Yes" if s["overtime"] else "No", f"{s['wellbeing_index']:.2f}"] for s in content["surveys"]]
        story.append(table(rows, ["Period", "Environment", "Job", "Relationships", "Work-life", "Involvement",
                                  "Overtime", "WBI"]))
    else:
        story.append(Paragraph("No survey responses yet.", st["body"]))

    story.append(Paragraph("Performance reviews", st["h1"]))
    if content["reviews"]:
        story.append(table([[r["review_period"], r["rating"], r["comments"] or "—", r["reviewer_name"]]
                            for r in content["reviews"]], ["Period", "Rating (1–4)", "Comments", "Reviewer"],
                           col_widths=[2.5 * cm, 2.5 * cm, 8 * cm, 3.5 * cm]))
    else:
        story.append(Paragraph("No performance reviews yet.", st["body"]))
    story += [Spacer(1, 0.5 * cm), Paragraph("This report contains only your own data. Survey scores describe how you "
                                             "answered; they are not an assessment of you.", st["note"])]
    return build_pdf(story, "Personal report", f"{content['organization']} · personal report · {e['employee_code']}")
