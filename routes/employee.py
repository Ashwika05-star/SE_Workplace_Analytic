"""Employee blueprint: own dashboard, survey, feedback, performance. Every page shows only the
logged-in employee's own data — there are no employee ids in these URLs to tamper with."""
from flask import Blueprint, abort, flash, redirect, render_template, send_file, url_for
from flask_login import current_user

from controllers.dashboard_controller import DashboardController
from controllers.report_controller import ReportController
from controllers.survey_controller import SurveyController
from forms.common import ConfirmForm
from forms.survey_forms import FeedbackForm, SurveyForm
from models import ROLE_EMPLOYEE
from utils.decorators import role_required

employee_bp = Blueprint("employee", __name__)


def _flash(result) -> None:
    flash(result.message, "success" if result.success else "danger")


@employee_bp.route("/dashboard")
@role_required(ROLE_EMPLOYEE)
def dashboard():
    return render_template("employee/dashboard.html", d=DashboardController().employee_dashboard(current_user.id),
                           reports=ReportController().list_reports(current_user.id), confirm_form=ConfirmForm())


@employee_bp.route("/survey", methods=["GET", "POST"])
@role_required(ROLE_EMPLOYEE)
def survey():
    controller = SurveyController()
    form = SurveyForm()
    if form.validate_on_submit():
        result = controller.submit_survey(current_user.id, form.answers())
        _flash(result)
        if result.success:
            return redirect(url_for("employee.dashboard"))
    return render_template("employee/survey.html", form=form, status=controller.request_survey(current_user.id))


@employee_bp.route("/feedback", methods=["GET", "POST"])
@role_required(ROLE_EMPLOYEE)
def feedback():
    controller = SurveyController()
    form = FeedbackForm()
    if form.validate_on_submit():
        result = controller.submit_feedback(current_user.id, form.category.data, form.message.data)
        _flash(result)
        if result.success:
            return redirect(url_for("employee.feedback"))
    return render_template("employee/feedback.html", form=form, items=controller.my_feedback(current_user.id))


@employee_bp.route("/performance")
@role_required(ROLE_EMPLOYEE)
def performance():
    return render_template("employee/performance.html", d=DashboardController().employee_dashboard(current_user.id))


@employee_bp.route("/report", methods=["POST"])
@role_required(ROLE_EMPLOYEE)
def report():
    if ConfirmForm().validate_on_submit():
        result = ReportController().request_report("employee_personal", current_user.id)
        _flash(result)
        if result.success:
            return redirect(url_for("employee.report_download", report_id=result.data["id"]))
    return redirect(url_for("employee.dashboard"))


@employee_bp.route("/reports/<int:report_id>/download")
@role_required(ROLE_EMPLOYEE)
def report_download(report_id: int):
    path, problem = ReportController().report_for_download(report_id, current_user.id)
    if path is None:
        abort(404 if problem == "not_found" else 403)
    return send_file(path, mimetype="application/pdf", as_attachment=True, download_name=path.name)
