"""Administrator blueprint (Section 13). Every route is admin-only."""
from flask import Blueprint, abort, flash, redirect, render_template, url_for
from flask_login import current_user
from werkzeug.utils import secure_filename

from controllers.admin_controller import AdminController
from forms.admin_forms import (
    BackupForm,
    ConfirmForm,
    DepartmentForm,
    ResetPasswordForm,
    RestoreUploadForm,
    SettingsForm,
    UserCreateForm,
    UserEditForm,
)
from models import ROLE_ADMIN
from utils.decorators import role_required

admin_bp = Blueprint("admin", __name__)


def _flash(result) -> None:
    flash(result.message, "success" if result.success else "danger")


def _or_404(obj):
    if obj is None:
        abort(404)
    return obj


@admin_bp.route("/dashboard")
@role_required(ROLE_ADMIN)
def dashboard():
    return render_template("admin/dashboard.html", summary=AdminController().dashboard_summary())


# ------------------------------------------------------------------ users
@admin_bp.route("/users")
@role_required(ROLE_ADMIN)
def users():
    return render_template("admin/users.html", users=AdminController().manage_users(), confirm_form=ConfirmForm())


@admin_bp.route("/users/new", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def user_create():
    form = UserCreateForm()
    if form.validate_on_submit():
        result = AdminController().create_user(
            form.username.data, form.email.data, form.full_name.data, form.role.data, form.password.data
        )
        _flash(result)
        if result.success:
            return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, title="Create user")


@admin_bp.route("/users/<int:user_id>/edit", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def user_edit(user_id: int):
    controller = AdminController()
    user = _or_404(controller.get_user(user_id))
    form = UserEditForm(obj=user)
    if form.validate_on_submit():
        result = controller.update_user(user, form.full_name.data, form.email.data, form.role.data, current_user)
        _flash(result)
        if result.success:
            return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, title=f"Edit user: {user.username}", user=user)


@admin_bp.route("/users/<int:user_id>/toggle-active", methods=["POST"])
@role_required(ROLE_ADMIN)
def user_toggle_active(user_id: int):
    controller = AdminController()
    user = _or_404(controller.get_user(user_id))
    if ConfirmForm().validate_on_submit():
        _flash(controller.set_user_active(user, not user.is_active, current_user))
    return redirect(url_for("admin.users"))


@admin_bp.route("/users/<int:user_id>/reset-password", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def user_reset_password(user_id: int):
    controller = AdminController()
    user = _or_404(controller.get_user(user_id))
    form = ResetPasswordForm()
    if form.validate_on_submit():
        _flash(controller.reset_password(user, form.password.data))
        return redirect(url_for("admin.users"))
    return render_template("admin/user_form.html", form=form, title=f"Reset password: {user.username}", user=user)


# ------------------------------------------------------------ departments
@admin_bp.route("/departments")
@role_required(ROLE_ADMIN)
def departments():
    return render_template("admin/departments.html", rows=AdminController().manage_departments(),
                           confirm_form=ConfirmForm())


@admin_bp.route("/departments/new", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def department_create():
    form = DepartmentForm()
    if form.validate_on_submit():
        result = AdminController().create_department(form.name.data, form.description.data)
        _flash(result)
        if result.success:
            return redirect(url_for("admin.departments"))
    return render_template("admin/department_form.html", form=form, title="Create department")


@admin_bp.route("/departments/<int:department_id>/edit", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def department_edit(department_id: int):
    controller = AdminController()
    dept = _or_404(controller.get_department(department_id))
    form = DepartmentForm(obj=dept)
    if form.validate_on_submit():
        result = controller.update_department(dept, form.name.data, form.description.data)
        _flash(result)
        if result.success:
            return redirect(url_for("admin.departments"))
    return render_template("admin/department_form.html", form=form, title=f"Edit department: {dept.name}")


@admin_bp.route("/departments/<int:department_id>/delete", methods=["POST"])
@role_required(ROLE_ADMIN)
def department_delete(department_id: int):
    controller = AdminController()
    dept = _or_404(controller.get_department(department_id))
    if ConfirmForm().validate_on_submit():
        _flash(controller.delete_department(dept))
    return redirect(url_for("admin.departments"))


# --------------------------------------------------------------- settings
@admin_bp.route("/settings", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def settings():
    controller = AdminController()
    current = controller.get_settings()
    form = SettingsForm()
    if not form.is_submitted():
        form.alpha.data = float(current["alpha"])
        form.correction_method.data = current["correction_method"]
        form.min_sample_size.data = int(current["min_sample_size"])
        form.min_group_size.data = int(current["min_group_size"])
        form.survey_open.data = current["survey_open"] == "true"
        form.current_survey_period.data = current["current_survey_period"]
        form.organization_name.data = current["organization_name"]
    if form.validate_on_submit():
        result = controller.configure_system(
            {field: form[field].data for field in (
                "alpha", "correction_method", "min_sample_size", "min_group_size",
                "survey_open", "current_survey_period", "organization_name")},
            current_user,
        )
        _flash(result)
        if result.success:
            return redirect(url_for("admin.settings"))
    return render_template("admin/settings.html", form=form)


# ---------------------------------------------------------- backup/restore
@admin_bp.route("/backups", methods=["GET", "POST"])
@role_required(ROLE_ADMIN)
def backups():
    controller = AdminController()
    form = BackupForm()
    if form.validate_on_submit():
        _flash(controller.backup_database(current_user, form.note.data))
        return redirect(url_for("admin.backups"))
    return render_template("admin/backups.html", form=form, upload_form=RestoreUploadForm(),
                           confirm_form=ConfirmForm(), backups=controller.list_backups())


@admin_bp.route("/backups/<int:backup_id>/restore", methods=["POST"])
@role_required(ROLE_ADMIN)
def backup_restore(backup_id: int):
    controller = AdminController()
    record = _or_404(controller.get_backup(backup_id))
    if not controller.backup_path_is_safe(record):
        abort(400)
    if ConfirmForm().validate_on_submit():
        _flash(controller.restore_database(record.file_path, current_user))
    return redirect(url_for("admin.backups"))


@admin_bp.route("/backups/restore-upload", methods=["POST"])
@role_required(ROLE_ADMIN)
def backup_restore_upload():
    controller = AdminController()
    form = RestoreUploadForm()
    if form.validate_on_submit():
        upload = form.backup_file.data
        path = controller.save_uploaded_backup(upload, secure_filename(upload.filename) or "backup.db")
        _flash(controller.restore_database(path, current_user))
    else:
        for errors in form.errors.values():
            for error in errors:
                flash(error, "danger")
    return redirect(url_for("admin.backups"))


# ------------------------------------------------------------- repository
@admin_bp.route("/repository")
@role_required(ROLE_ADMIN)
def repository():
    return render_template("admin/repository.html", stats=AdminController().repository_stats(),
                           confirm_form=ConfirmForm())


@admin_bp.route("/repository/datasets/<int:dataset_id>/archive", methods=["POST"])
@role_required(ROLE_ADMIN)
def dataset_archive(dataset_id: int):
    controller = AdminController()
    dataset = _or_404(controller.get_dataset(dataset_id))
    if ConfirmForm().validate_on_submit():
        _flash(controller.archive_dataset(dataset))
    return redirect(url_for("admin.repository"))


@admin_bp.route("/repository/datasets/<int:dataset_id>/delete", methods=["POST"])
@role_required(ROLE_ADMIN)
def dataset_delete(dataset_id: int):
    controller = AdminController()
    dataset = _or_404(controller.get_dataset(dataset_id))
    if ConfirmForm().validate_on_submit():
        _flash(controller.delete_dataset(dataset))
    return redirect(url_for("admin.repository"))
