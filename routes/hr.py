"""HR Manager blueprint."""
from flask import Blueprint, render_template

from models import ROLE_HR
from utils.decorators import role_required

hr_bp = Blueprint("hr", __name__)


@hr_bp.route("/dashboard")
@role_required(ROLE_HR)
def dashboard():
    return render_template("hr/dashboard.html")
