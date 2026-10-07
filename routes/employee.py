"""Employee blueprint."""
from flask import Blueprint, render_template
from flask_login import current_user

from controllers.dashboard_controller import DashboardController
from models import ROLE_EMPLOYEE
from utils.decorators import role_required

employee_bp = Blueprint("employee", __name__)


@employee_bp.route("/dashboard")
@role_required(ROLE_EMPLOYEE)
def dashboard():
    context = DashboardController().employee_dashboard(current_user.id)
    return render_template("employee/dashboard.html", **context)
