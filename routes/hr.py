"""HR Manager blueprint."""
from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user

from analysis import ANALYSIS_CLASSES, ANALYSIS_DESCRIPTIONS
from controllers.analysis_controller import AnalysisController
from controllers.dataset_controller import DatasetController
from forms.common import ConfirmForm
from forms.analysis_forms import ANY, AnalysisForm
from forms.dataset_forms import CleaningForm, DatasetUploadForm
from models import ROLE_HR
from utils.decorators import role_required

hr_bp = Blueprint("hr", __name__)


def _flash(result) -> None:
    flash(result.message, "success" if result.success else "danger")


@hr_bp.route("/dashboard")
@role_required(ROLE_HR)
def dashboard():
    return render_template("hr/dashboard.html")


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
    form = AnalysisForm()
    departments = sorted(set(options["historical_departments"]) | set(options["live_departments"]))
    form.department.choices = [ANY] + [(d, d) for d in departments]
    form.survey_period.choices = [(p, p) for p in options["survey_periods"]] or [("", "No survey responses yet")]
    if not form.is_submitted() and options["current_survey_period"] in options["survey_periods"]:
        form.survey_period.data = options["current_survey_period"]
    if form.validate_on_submit():
        result = controller.start_analysis(analysis_type, form.source.data, form.filters(), current_user.id,
                                           survey_period=form.survey_period.data or None)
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
                           insights=saved["insights"])
