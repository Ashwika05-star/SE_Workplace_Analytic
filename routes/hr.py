"""HR Manager blueprint."""
from datetime import date

from flask import Blueprint, abort, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user

from analysis import ANALYSIS_CLASSES, ANALYSIS_DESCRIPTIONS
from controllers.analysis_controller import AnalysisController
from controllers.dashboard_controller import DashboardController
from controllers.dataset_controller import DatasetController
from controllers.employee_controller import EmployeeController
from controllers.report_controller import ReportController
from forms.common import ConfirmForm
from forms.analysis_forms import ANY, AnalysisForm
from forms.dataset_forms import CleaningForm, DatasetUploadForm
from forms.employee_forms import EmployeeForm, PerformanceReviewForm
from models import ROLE_HR
from utils.decorators import role_required

hr_bp = Blueprint("hr", __name__)


def _flash(result) -> None:
    flash(result.message, "success" if result.success else "danger")


@hr_bp.route("/dashboard")
@role_required(ROLE_HR)
def dashboard():
    source = request.args.get("source", "historical")
    department = request.args.get("department") or None
    data = DashboardController().apply_filter(source, department)
    # Display-only extras for the activity column: the latest saved results and unread feedback.
    new_feedback = EmployeeController().list_feedback("new")
    return render_template("hr/dashboard.html", dash=data,
                           recent_results=AnalysisController().list_results(limit=3),
                           new_feedback=new_feedback[:3], new_feedback_count=len(new_feedback))


# --------------------------------------------------------------- datasets
@hr_bp.route("/datasets")
@role_required(ROLE_HR)
def datasets():
    return render_template("hr/datasets.html", datasets=DatasetController().list_datasets())


@hr_bp.route("/datasets/upload", methods=["GET", "POST"])
@role_required(ROLE_HR)
def dataset_upload():
    form = DatasetUploadForm()
    if form.validate_on_submit():
        result = DatasetController().upload_dataset(form.csv_file.data, form.name.data, current_user.id)
        _flash(result)
        if result.data:
            return redirect(url_for("hr.dataset_detail", dataset_id=result.data["id"]))
    return render_template("hr/dataset_upload.html", form=form)


@hr_bp.route("/datasets/<int:dataset_id>")
@role_required(ROLE_HR)
def dataset_detail(dataset_id: int):
    controller = DatasetController()
    dataset = controller.get_dataset(dataset_id)
    if dataset is None:
        abort(404)
    form = CleaningForm()
    if dataset["cleaning_log"]:
        form.options.data = dataset["cleaning_log"].get("options_selected", [])
    return render_template("hr/dataset_detail.html", dataset=dataset, form=form, confirm_form=ConfirmForm())


@hr_bp.route("/datasets/<int:dataset_id>/clean", methods=["POST"])
@role_required(ROLE_HR)
def dataset_clean(dataset_id: int):
    form = CleaningForm()
    if form.validate_on_submit():
        _flash(DatasetController().clean_dataset(dataset_id, form.options.data or []))
    return redirect(url_for("hr.dataset_detail", dataset_id=dataset_id) + "#cleaning")


@hr_bp.route("/datasets/<int:dataset_id>/store", methods=["POST"])
@role_required(ROLE_HR)
def dataset_store(dataset_id: int):
    if ConfirmForm().validate_on_submit():
        _flash(DatasetController().store_dataset(dataset_id))
    return redirect(url_for("hr.dataset_detail", dataset_id=dataset_id))


@hr_bp.route("/datasets/<int:dataset_id>/activate", methods=["POST"])
@role_required(ROLE_HR)
def dataset_activate(dataset_id: int):
    if ConfirmForm().validate_on_submit():
        _flash(DatasetController().set_active_dataset(dataset_id))
    return redirect(url_for("hr.dataset_detail", dataset_id=dataset_id))


# --------------------------------------------------------------- analysis
def _analysis_menu() -> list:
    return [{"type": key, "title": cls.title, "description": ANALYSIS_DESCRIPTIONS[key]}
            for key, cls in ANALYSIS_CLASSES.items()]


def _analysis_form(options: dict) -> AnalysisForm:
    """The data source + filter form, with department and period choices read from the data."""
    form = AnalysisForm()
    departments = sorted(set(options["historical_departments"]) | set(options["live_departments"]))
    form.department.choices = [ANY] + [(d, d) for d in departments]
    form.survey_period.choices = [(p, p) for p in options["survey_periods"]] or [("", "No survey responses yet")]
    if not form.is_submitted() and options["current_survey_period"] in options["survey_periods"]:
        form.survey_period.data = options["current_survey_period"]
    return form


@hr_bp.route("/analysis")
@role_required(ROLE_HR)
def analysis_index():
    controller = AnalysisController()
    return render_template("hr/analysis_index.html", analyses=_analysis_menu(),
                           results=controller.list_results(limit=10), options=controller.filter_options())


@hr_bp.route("/analysis/<analysis_type>", methods=["GET", "POST"])
@role_required(ROLE_HR)
def analysis_run(analysis_type: str):
    if analysis_type not in ANALYSIS_CLASSES:
        abort(404)
    controller = AnalysisController()
    options = controller.filter_options()
    form = _analysis_form(options)
    if form.validate_on_submit():
        result = controller.start_analysis(analysis_type, form.source.data, form.filters(), current_user.id,
                                           survey_period=form.survey_period.data or None,
                                           stratify_factor=form.stratify_factor.data or None)
        _flash(result)
        if result.success:
            return redirect(url_for("hr.analysis_result", result_id=result.data["id"]))
    meta = next(a for a in _analysis_menu() if a["type"] == analysis_type)
    return render_template("hr/analysis_form.html", form=form, analysis=meta, options=options)


@hr_bp.route("/analysis/results")
@role_required(ROLE_HR)
def analysis_results():
    return render_template("hr/analysis_results.html", results=AnalysisController().list_results(limit=200))


@hr_bp.route("/analysis/results/<int:result_id>")
@role_required(ROLE_HR)
def analysis_result(result_id: int):
    saved = AnalysisController().get_result(result_id)
    if saved is None:
        abort(404)
    return render_template("hr/analysis_result.html", saved=saved, result=saved["results"],
                           insights=saved["insights"], confirm_form=ConfirmForm())


# -------------------------------------------------------------- employees
def _employee_form_values(form: EmployeeForm) -> dict:
    return {field: form[field].data for field in ("full_name", "department_id", "job_role", "job_level",
                                                   "date_joined", "employment_status", "exit_date")}


@hr_bp.route("/employees")
@role_required(ROLE_HR)
def employees():
    status = request.args.get("status") or None
    return render_template("hr/employees.html", employees=EmployeeController().list_employees(status), status=status)


@hr_bp.route("/employees/new", methods=["GET", "POST"])
@role_required(ROLE_HR)
def employee_create():
    controller = EmployeeController()
    form = EmployeeForm()
    form.department_id.choices = controller.department_choices()
    del form.employment_status, form.exit_date  # a new employee is always active
    if form.validate_on_submit():
        values = {field: form[field].data for field in ("full_name", "department_id", "job_role", "job_level",
                                                         "date_joined")}
        result = controller.add_employee(values)
        _flash(result)
        if result.success:
            return redirect(url_for("hr.employee_detail", employee_id=result.data["id"]))
    return render_template("hr/employee_form.html", form=form, title="Add employee")


@hr_bp.route("/employees/<int:employee_id>")
@role_required(ROLE_HR)
def employee_detail(employee_id: int):
    details = EmployeeController().view_employee_details(employee_id)
    if details is None:
        abort(404)
    review_form = PerformanceReviewForm(data={"review_period": details["current_review_period"]})
    return render_template("hr/employee_detail.html", d=details, review_form=review_form, confirm_form=ConfirmForm())


@hr_bp.route("/employees/<int:employee_id>/edit", methods=["GET", "POST"])
@role_required(ROLE_HR)
def employee_edit(employee_id: int):
    controller = EmployeeController()
    details = controller.view_employee_details(employee_id)
    if details is None:
        abort(404)
    employee = details["employee"]
    form = EmployeeForm(data={**employee, "date_joined": _to_date(employee["date_joined"]),
                              "exit_date": _to_date(employee["exit_date"])})
    form.department_id.choices = controller.department_choices()
    if form.validate_on_submit():
        result = controller.update_employee(employee_id, _employee_form_values(form))
        _flash(result)
        if result.success:
            return redirect(url_for("hr.employee_detail", employee_id=employee_id))
    return render_template("hr/employee_form.html", form=form, title=f"Edit {employee['employee_code']}")


@hr_bp.route("/employees/<int:employee_id>/delete", methods=["POST"])
@role_required(ROLE_HR)
def employee_delete(employee_id: int):
    if ConfirmForm().validate_on_submit():
        result = EmployeeController().delete_employee(employee_id)
        _flash(result)
        if result.success:
            return redirect(url_for("hr.employees"))
    return redirect(url_for("hr.employee_detail", employee_id=employee_id))


@hr_bp.route("/employees/<int:employee_id>/reviews", methods=["POST"])
@role_required(ROLE_HR)
def employee_review(employee_id: int):
    form = PerformanceReviewForm()
    if form.validate_on_submit():
        _flash(EmployeeController().add_performance_review(employee_id, form.review_period.data, form.rating.data,
                                                           form.comments.data, current_user.id))
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
    return redirect(url_for("hr.employee_detail", employee_id=employee_id) + "#reviews")


def _to_date(value):
    return date.fromisoformat(value) if value else None


# --------------------------------------------------------------- feedback
@hr_bp.route("/feedback")
@role_required(ROLE_HR)
def feedback():
    status = request.args.get("status") or None
    return render_template("hr/feedback.html", items=EmployeeController().list_feedback(status), status=status,
                           confirm_form=ConfirmForm())


@hr_bp.route("/feedback/<int:feedback_id>/reviewed", methods=["POST"])
@role_required(ROLE_HR)
def feedback_reviewed(feedback_id: int):
    if ConfirmForm().validate_on_submit():
        _flash(EmployeeController().mark_feedback_reviewed(feedback_id))
    return redirect(url_for("hr.feedback"))


# ---------------------------------------------------------------- reports
@hr_bp.route("/analysis/results/<int:result_id>/report", methods=["POST"])
@role_required(ROLE_HR)
def analysis_report(result_id: int):
    if not ConfirmForm().validate_on_submit():
        return redirect(url_for("hr.analysis_result", result_id=result_id))
    result = ReportController().request_report("hr_analysis", current_user.id, analysis_result_id=result_id)
    _flash(result)
    if not result.success:
        return redirect(url_for("hr.analysis_result", result_id=result_id))
    return redirect(url_for("hr.reports"))


@hr_bp.route("/reports")
@role_required(ROLE_HR)
def reports():
    return render_template("hr/reports.html", reports=ReportController().list_reports(current_user.id))


@hr_bp.route("/reports/<int:report_id>/download")
@role_required(ROLE_HR)
def report_download(report_id: int):
    path, problem = ReportController().report_for_download(report_id, current_user.id)
    if path is None:
        abort(404 if problem == "not_found" else 403)
    return send_file(path, mimetype="application/pdf", as_attachment=True, download_name=path.name)


@hr_bp.route("/analysis/results/<int:result_id>/reproduce", methods=["POST"])
@role_required(ROLE_HR)
def analysis_reproduce(result_id: int):
    if not ConfirmForm().validate_on_submit():
        return redirect(url_for("hr.analysis_result", result_id=result_id))
    result = AnalysisController().reproduce_analysis(result_id)
    if not result.success:
        _flash(result)
        return redirect(url_for("hr.analysis_result", result_id=result_id))
    return render_template("hr/reproduce.html", r=result.data, message=result.message)


# ------------------------------------------------- Phase 11: question wizard
@hr_bp.route("/questions")
@role_required(ROLE_HR)
def questions():
    controller = AnalysisController()
    return render_template("hr/questions.html", questions=controller.list_questions(),
                           results=controller.list_results(limit=10, analysis_type="question"))


@hr_bp.route("/questions/<question_id>", methods=["GET", "POST"])
@role_required(ROLE_HR)
def question_ask(question_id: str):
    controller = AnalysisController()
    question = next((q for q in controller.list_questions() if q["id"] == question_id), None)
    if question is None:
        abort(404)
    options = controller.filter_options()
    form = _analysis_form(options)
    if form.validate_on_submit():
        result = controller.ask_research_question(question_id, form.source.data, form.filters(), current_user.id,
                                                  survey_period=form.survey_period.data or None)
        _flash(result)
        if result.success:
            return redirect(url_for("hr.analysis_result", result_id=result.data["id"]))
    return render_template("hr/question_form.html", form=form, question=question, options=options)


# ---------------------------------------------- Phase 11: benchmark, hotspots
@hr_bp.route("/benchmark")
@role_required(ROLE_HR)
def benchmark():
    controller = AnalysisController()
    options = controller.filter_options()
    period = request.args.get("survey_period") or options["current_survey_period"]
    return render_template("hr/benchmark.html", b=controller.compare_with_benchmark(period), options=options)


@hr_bp.route("/hotspots")
@role_required(ROLE_HR)
def hotspots():
    controller = AnalysisController()
    options = controller.filter_options()
    source = request.args.get("source", "historical")
    period = request.args.get("survey_period") or options["current_survey_period"]
    return render_template("hr/hotspots.html", h=controller.wellbeing_hotspots(source, period), options=options)
