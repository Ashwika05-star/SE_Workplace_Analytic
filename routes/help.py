"""Methodology & Help (Phase 11) — for every logged-in role; HR sees the full version."""
from flask import Blueprint, render_template
from flask_login import current_user

from analysis.glossary import GLOSSARY
from controllers.help_controller import HelpController
from models import ROLE_ADMIN, ROLE_EMPLOYEE, ROLE_HR
from utils.decorators import role_required

help_bp = Blueprint("help", __name__)


@help_bp.record_once
def register_glossary(state) -> None:
    """Glossary terms for the "?" links next to statistics (components.help_link). A Jinja *global*,
    not a context processor, because macros imported from components.html cannot see the context."""
    state.app.jinja_env.globals["glossary_terms"] = GLOSSARY


@help_bp.route("/help")
@role_required(ROLE_EMPLOYEE, ROLE_HR, ROLE_ADMIN)
def methodology():
    return render_template("help/methodology.html", m=HelpController().view_methodology(current_user.role))
