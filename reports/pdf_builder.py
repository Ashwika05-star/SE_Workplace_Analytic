"""Small ReportLab toolkit shared by both reports: styles, tables, images, page footer."""
from __future__ import annotations

import io
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from analysis.visualization import THEME

PRIMARY = colors.HexColor(THEME["categorical"][0])
MUTED = colors.HexColor(THEME["muted_text_color"])
GRID = colors.HexColor(THEME["axis_color"])
HEADER_BG = colors.HexColor(THEME["grid_color"])


def styles() -> dict:
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("title", parent=base["Title"], fontSize=22, leading=28, alignment=TA_CENTER),
        "subtitle": ParagraphStyle("subtitle", parent=base["Normal"], fontSize=12, alignment=TA_CENTER,
                                   textColor=MUTED, leading=16),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontSize=15, textColor=PRIMARY, spaceBefore=6),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontSize=12, spaceBefore=8),
        "body": ParagraphStyle("body", parent=base["Normal"], fontSize=9.5, leading=13),
        "small": ParagraphStyle("small", parent=base["Normal"], fontSize=8, leading=10, textColor=MUTED),
        "cell": ParagraphStyle("cell", parent=base["Normal"], fontSize=7.5, leading=9),
        "note": ParagraphStyle("note", parent=base["Italic"], fontSize=9, leading=12, textColor=MUTED),
    }


def esc(value) -> str:
    """Escape text for ReportLab's mini-HTML paragraphs."""
    text = "—" if value is None else str(value)
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def table(rows: list, header: list, col_widths=None) -> Table:
    """A themed table. Cells are wrapped as Paragraphs so long text breaks across lines."""
    st = styles()["cell"]
    data = [[Paragraph(f"<b>{esc(h)}</b>", st) for h in header]]
    data += [[Paragraph(esc(c), st) for c in row] for row in rows]
    t = Table(data, colWidths=col_widths, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), HEADER_BG),
        ("GRID", (0, 0), (-1, -1), 0.4, GRID),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 2), ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
    ]))
    return t


def key_values(pairs: list) -> Table:
    st = styles()["cell"]
    t = Table([[Paragraph(f"<b>{esc(k)}</b>", st), Paragraph(esc(v), st)] for k, v in pairs],
              colWidths=[5 * cm, 11.5 * cm])
    t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.4, GRID), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    return t


def png(image_bytes: bytes, width_cm: float = 16.5) -> Image:
    image = Image(io.BytesIO(image_bytes))
    ratio = image.imageHeight / float(image.imageWidth)
    image.drawWidth, image.drawHeight = width_cm * cm, width_cm * cm * ratio
    return image


def build_pdf(story: list, title: str, footer: str) -> bytes:
    """Render the story to PDF bytes with a page-number footer on every page."""
    buffer = io.BytesIO()

    def on_page(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(MUTED)
        canvas.drawString(2 * cm, 1.2 * cm, footer)
        canvas.drawRightString(A4[0] - 2 * cm, 1.2 * cm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(buffer, pagesize=A4, title=title, author=footer, leftMargin=2 * cm, rightMargin=2 * cm,
                            topMargin=2 * cm, bottomMargin=2 * cm)
    doc.build(story, onFirstPage=on_page, onLaterPages=on_page)
    return buffer.getvalue()


def generated_line(generated_by: str) -> str:
    return f"Generated {datetime.now():%Y-%m-%d %H:%M} by {generated_by}"


__all__ = ["PageBreak", "Paragraph", "Spacer", "build_pdf", "cm", "esc", "generated_line", "key_values", "png",
           "styles", "table"]
