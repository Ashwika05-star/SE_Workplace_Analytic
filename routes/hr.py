"""HR Manager blueprint."""
from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user

from controllers.dataset_controller import DatasetController
from forms.common import ConfirmForm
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
