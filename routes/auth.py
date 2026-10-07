"""Authentication routes: login, logout, register."""
from flask import Blueprint, flash, redirect, render_template, url_for
from flask_login import current_user, login_required

from controllers.authentication_controller import AuthenticationController
from forms.auth_forms import LoginForm, LogoutForm, RegistrationForm

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/")
def index():
    if current_user.is_authenticated:
        return redirect(url_for(AuthenticationController.dashboard_endpoint(current_user.role)))
    return redirect(url_for("auth.login"))


@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if current_user.is_authenticated:
        return redirect(url_for("auth.index"))
    form = LoginForm()
    if form.validate_on_submit():
        result = AuthenticationController().authenticate_user(
            form.username.data, form.password.data, form.remember.data
        )
        if result.success:
            flash(result.message, "success")
            return redirect(url_for(AuthenticationController.dashboard_endpoint(result.user["role"])))
        flash(result.message, "danger")
    return render_template("auth/login.html", form=form)


@auth_bp.route("/logout", methods=["POST"])
@login_required
def logout():
    # POST + CSRF token so another website cannot silently log the user out.
    if LogoutForm().validate_on_submit():
        AuthenticationController().logout()
        flash("You have been logged out.", "info")
    return redirect(url_for("auth.login"))


@auth_bp.route("/register", methods=["GET", "POST"])
def register():
    if current_user.is_authenticated:
        return redirect(url_for("auth.index"))
    form = RegistrationForm()
    if form.validate_on_submit():
        result = AuthenticationController().register_with_code(
            form.employee_code.data, form.username.data, form.email.data, form.password.data
        )
        if result.success:
            flash(result.message, "success")
            return redirect(url_for("auth.login"))
        flash(result.message, "danger")
    return render_template("auth/register.html", form=form)
