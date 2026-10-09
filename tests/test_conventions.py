"""Automated checks for the CLAUDE.md conventions (Sections 1, 4 and 17).

These keep the code API-ready (controllers return data, not HTML) and redesign-ready
(no inline styles or hard-coded colours outside the :root theme block).
"""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "templates"
HEX_OR_RGB = re.compile(r"#[0-9a-fA-F]{3,8}\b|rgba?\(")


def _templates():
    return sorted(TEMPLATES.rglob("*.html"))


def test_no_inline_styles_in_templates():
    offenders = [str(p.relative_to(ROOT)) for p in _templates() if re.search(r"\sstyle\s*=", p.read_text())]
    assert offenders == []


def test_no_hard_coded_colours_in_templates_or_js():
    files = _templates() + sorted((ROOT / "static" / "js").glob("*.js"))
    offenders = [str(p.relative_to(ROOT)) for p in files if HEX_OR_RGB.search(p.read_text())]
    assert offenders == []


def test_no_inline_styles_set_from_js():
    """Scripts toggle classes and attributes; they never write inline styles (redesign rule)."""
    offenders = [str(p.relative_to(ROOT)) for p in sorted((ROOT / "static" / "js").glob("*.js"))
                 if re.search(r"\.style\.|setAttribute\(\s*[\"']style", p.read_text())]
    assert offenders == []


def test_frontend_assets_are_local():
    """Everything the pages load is served from static/ so the demo works offline."""
    remote = re.compile(r"""(?:src|href)\s*=\s*["']https?://""")
    offenders = [str(p.relative_to(ROOT)) for p in _templates() if remote.search(p.read_text())]
    assert offenders == []


def test_css_colours_only_in_single_root_block():
    css = (ROOT / "static" / "css" / "app.css").read_text()
    assert css.count(":root") == 1
    root_block = css[css.index(":root"):css.index("}", css.index(":root")) + 1]
    outside = css.replace(root_block, "")
    assert not HEX_OR_RGB.search(outside), "colours must be CSS variables defined in :root"


def test_every_page_extends_base():
    # Partials live in templates/partials/ or start with "_" (included fragments, not pages).
    pages = [p for p in _templates() if "partials" not in p.parts and p.name != "base.html" and not p.name.startswith("_")]
    assert pages, "no page templates found"
    missing = [str(p.relative_to(ROOT)) for p in pages if '{% extends "base.html" %}' not in p.read_text()]
    assert missing == []


def test_controllers_never_produce_html():
    for path in (ROOT / "controllers").glob("*.py"):
        source = path.read_text()
        for forbidden in ("render_template", "markupsafe", "Markup(", "flash("):
            assert forbidden not in source, f"{path.name} uses {forbidden}"


def test_analysis_package_has_no_flask_or_database_imports():
    analysis = ROOT / "analysis"
    if not analysis.exists():
        return
    for path in analysis.glob("*.py"):
        source = path.read_text()
        assert not re.search(r"^\s*(from|import)\s+(flask|sqlalchemy|flask_sqlalchemy|app_core|models)\b",
                             source, re.MULTILINE), path.name
