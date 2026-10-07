"""Administrator blueprint."""
from flask import Blueprint, render_template

from models import ROLE_ADMIN
from utils.decorators import role_required

admin_bp = Blueprint("admin", __name__)


@admin_bp.route("/dashboard")
@role_required(ROLE_ADMIN)
def dashboard():
    return render_template("admin/dashboard.html")
