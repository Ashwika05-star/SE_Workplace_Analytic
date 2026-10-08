"""REST API v1 (Phase 10) — JSON endpoints for external frontends.

The API reuses the same controllers as the HTML pages (they return plain dicts), so every rule —
validation, privacy, never mixing data sources — is identical. Only the transport differs.

Authentication, either:
  * `Authorization: Bearer <token>` from POST /api/v1/auth/token (signed with itsdangerous), or
  * the normal session cookie of a logged-in browser user. Session-authenticated requests that
    change data must send the CSRF token in an `X-CSRFToken` header (token requests need not:
    a cross-site page cannot read or attach someone's bearer token).
Roles are the same as in the HTML routes: 401 = not authenticated, 403 = wrong role.
CORS headers are only sent for origins listed in config CORS_ORIGINS.
"""
from __future__ import annotations

from datetime import date
from functools import wraps
from typing import Callable

from flask import Blueprint, current_app, g, jsonify, request, send_file
from flask_login import current_user
from flask_wtf.csrf import validate_csrf
from wtforms import ValidationError

from analysis import ANALYSIS_CLASSES, ANALYSIS_DESCRIPTIONS
from app_core.extensions import csrf
from controllers.analysis_controller import AnalysisController
from controllers.authentication_controller import AuthenticationController
from controllers.dashboard_controller import DashboardController
from controllers.dataset_controller import DatasetController
from controllers.employee_controller import EmployeeController
from controllers.help_controller import HelpController
from controllers.report_controller import ReportController
from controllers.survey_controller import SurveyController
from models import ROLE_ADMIN, ROLE_EMPLOYEE, ROLE_HR

api_bp = Blueprint("api", __name__)
csrf.exempt(api_bp)  # CSRF is checked below, only for session-cookie requests

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


# ------------------------------------------------------------ plumbing
def _error(message: str, status: int, **extra):
    return jsonify({"error": message, **extra}), status


def _from_result(result, success_status: int = 200):
    """ActionResult -> JSON response. Failures: 404 for 'not found', otherwise 400."""
    if result.success:
        return jsonify(result.to_dict()), success_status
    status = 404 if "not found" in result.message.lower() else 400
    return jsonify(result.to_dict()), status


@api_bp.before_request
def authenticate():
    """Identify the caller (token first, then session) and enforce CSRF for cookie sessions."""
    if request.method == "OPTIONS":
        return ("", 204)  # CORS preflight; headers are added in add_cors_headers
    g.api_user, g.api_auth = None, None
    header = request.headers.get("Authorization", "")
    if header.startswith("Bearer "):
        g.api_user = AuthenticationController().verify_api_token(header[7:].strip())
        if g.api_user is None:
            return _error("Invalid or expired token.", 401)
        g.api_auth = "token"
    elif request.endpoint == "api.token":
        return None  # the token endpoint authenticates with username + password itself
    elif current_user.is_authenticated:
        g.api_user, g.api_auth = current_user.to_dict(), "session"
        if request.method in UNSAFE_METHODS and current_app.config.get("WTF_CSRF_ENABLED", True):
            try:
                validate_csrf(request.headers.get("X-CSRFToken", ""))
            except ValidationError:
                return _error("Missing or invalid X-CSRFToken header for a session-authenticated request.", 400)
    return None


@api_bp.after_request
def add_cors_headers(response):
    origin = request.headers.get("Origin")
    if origin and origin in current_app.config.get("CORS_ORIGINS", []):
        response.headers["Access-Control-Allow-Origin"] = origin
        response.headers["Vary"] = "Origin"
        response.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type, X-CSRFToken"
        response.headers["Access-Control-Allow-Methods"] = "GET, POST, PUT, DELETE, OPTIONS"
        response.headers["Access-Control-Max-Age"] = "600"
    return response


def api_roles(*roles: str) -> Callable:
    """Same role rules as role_required, answering in JSON: 401 without auth, 403 for a wrong role."""

    def decorator(view: Callable) -> Callable:
        @wraps(view)
        def wrapped(*args, **kwargs):
            if g.get("api_user") is None:
                return _error("Authentication required.", 401)
            if roles and g.api_user["role"] not in roles:
                return _error("Forbidden for your role.", 403)
            return view(*args, **kwargs)

        return wrapped

    return decorator


def _json() -> dict:
    return request.get_json(silent=True) or {}


def _parse_date(value):
    try:
        return date.fromisoformat(value) if value else None
    except (TypeError, ValueError):
        return "invalid"


# ------------------------------------------------------------------ auth
@api_bp.route("/auth/token", methods=["POST"])
def token():
    body = _json()
    result = AuthenticationController().issue_api_token(body.get("username"), body.get("password"))
    if not result.success:
        return _error(result.message, 401)
    return jsonify({"token": result.user.pop("token"), "token_type": "Bearer",
                    "expires_in": result.user.pop("expires_in"), "user": result.user})


@api_bp.route("/auth/me")
@api_roles()
def me():
    return jsonify({"user": g.api_user, "authenticated_with": g.api_auth})


# ------------------------------------------------------------- employees
@api_bp.route("/employees")
@api_roles(ROLE_HR)
def employees_list():
    return jsonify({"employees": EmployeeController().list_employees(request.args.get("status"))})


def _employee_values(body: dict, include_status: bool) -> dict:
    values = {k: body.get(k) for k in ("full_name", "department_id", "job_role", "job_level")}
    values["date_joined"] = _parse_date(body.get("date_joined"))
    if include_status:
        values["employment_status"] = body.get("employment_status", "active")
        values["exit_date"] = _parse_date(body.get("exit_date"))
    return values


@api_bp.route("/employees", methods=["POST"])
@api_roles(ROLE_HR)
def employees_create():
    return _from_result(EmployeeController().add_employee(_employee_values(_json(), False)), 201)


@api_bp.route("/employees/<int:employee_id>")
@api_roles(ROLE_HR)
def employees_get(employee_id: int):
    details = EmployeeController().view_employee_details(employee_id)
    return jsonify(details) if details else _error("Employee not found.", 404)


@api_bp.route("/employees/<int:employee_id>", methods=["PUT"])
@api_roles(ROLE_HR)
def employees_update(employee_id: int):
    return _from_result(EmployeeController().update_employee(employee_id, _employee_values(_json(), True)))


@api_bp.route("/employees/<int:employee_id>", methods=["DELETE"])
@api_roles(ROLE_HR)
def employees_delete(employee_id: int):
    return _from_result(EmployeeController().delete_employee(employee_id))


@api_bp.route("/employees/<int:employee_id>/reviews", methods=["POST"])
@api_roles(ROLE_HR)
def employees_review(employee_id: int):
    body = _json()
    return _from_result(EmployeeController().add_performance_review(
        employee_id, body.get("review_period"), body.get("rating"), body.get("comments"), g.api_user["id"]), 201)


@api_bp.route("/feedback")
@api_roles(ROLE_HR)
def feedback_inbox():
    return jsonify({"feedback": EmployeeController().list_feedback(request.args.get("status"))})


# --------------------------------------------------------------- surveys
@api_bp.route("/surveys/current")
@api_roles(ROLE_EMPLOYEE)
def survey_current():
    return jsonify(SurveyController().request_survey(g.api_user["id"]))


@api_bp.route("/surveys", methods=["POST"])
@api_roles(ROLE_EMPLOYEE)
def survey_submit():
    return _from_result(SurveyController().submit_survey(g.api_user["id"], _json()), 201)


@api_bp.route("/surveys/mine")
@api_roles(ROLE_EMPLOYEE)
def survey_history():
    data = DashboardController().employee_dashboard(g.api_user["id"])
    return jsonify({"surveys": data["history"]})


@api_bp.route("/feedback", methods=["POST"])
@api_roles(ROLE_EMPLOYEE)
def feedback_submit():
    body = _json()
    return _from_result(SurveyController().submit_feedback(g.api_user["id"], body.get("category"),
                                                           body.get("message")), 201)


# -------------------------------------------------------------- datasets
@api_bp.route("/datasets")
@api_roles(ROLE_HR)
def datasets_list():
    return jsonify({"datasets": DatasetController().list_datasets(),
                    "cleaning_options": DatasetController.cleaning_options()})


@api_bp.route("/datasets", methods=["POST"])
@api_roles(ROLE_HR)
def datasets_upload():
    upload = request.files.get("file")
    if upload is None or not upload.filename:
        return _error("Send the CSV as multipart/form-data field 'file'.", 400)
    result = DatasetController().upload_dataset(upload, request.form.get("name", ""), g.api_user["id"])
    if result.data is None:  # not a CSV: nothing was stored
        return _from_result(result)
    return jsonify(result.to_dict()), 201 if result.success else 422


@api_bp.route("/datasets/<int:dataset_id>")
@api_roles(ROLE_HR)
def datasets_get(dataset_id: int):
    dataset = DatasetController().get_dataset(dataset_id)
    return jsonify(dataset) if dataset else _error("Dataset not found.", 404)


@api_bp.route("/datasets/<int:dataset_id>/validate", methods=["POST"])
@api_roles(ROLE_HR)
def datasets_validate(dataset_id: int):
    return _from_result(DatasetController().validate_dataset(dataset_id))


@api_bp.route("/datasets/<int:dataset_id>/clean", methods=["POST"])
@api_roles(ROLE_HR)
def datasets_clean(dataset_id: int):
    return _from_result(DatasetController().clean_dataset(dataset_id, _json().get("options", [])))


@api_bp.route("/datasets/<int:dataset_id>/store", methods=["POST"])
@api_roles(ROLE_HR)
def datasets_store(dataset_id: int):
    return _from_result(DatasetController().store_dataset(dataset_id))


@api_bp.route("/datasets/<int:dataset_id>/activate", methods=["POST"])
@api_roles(ROLE_HR)
def datasets_activate(dataset_id: int):
    return _from_result(DatasetController().set_active_dataset(dataset_id))


# -------------------------------------------------------------- analyses
@api_bp.route("/analyses/types")
@api_roles(ROLE_HR)
def analyses_types():
    return jsonify({"types": [{"type": k, "title": cls.title, "description": ANALYSIS_DESCRIPTIONS[k]}
                              for k, cls in ANALYSIS_CLASSES.items()],
                    "sources": ["historical", "survey"],
                    "filters": ["department", "gender", "age_band", "job_level", "overtime"],
                    "options": AnalysisController().filter_options()})


@api_bp.route("/analyses")
@api_roles(ROLE_HR)
def analyses_list():
    return jsonify({"results": AnalysisController().list_results(limit=int(request.args.get("limit", 50)))})


@api_bp.route("/analyses", methods=["POST"])
@api_roles(ROLE_HR)
def analyses_run():
    body = _json()
    result = AnalysisController().start_analysis(
        body.get("analysis_type"), body.get("source", "historical"), body.get("filters") or {}, g.api_user["id"],
        survey_period=body.get("survey_period"), stratify_factor=body.get("stratify_factor"))
    return _from_result(result, 201)


@api_bp.route("/analyses/<int:result_id>")
@api_roles(ROLE_HR)
def analyses_get(result_id: int):
    saved = AnalysisController().get_result(result_id)
    return jsonify(saved) if saved else _error("Analysis result not found.", 404)


# ------------------------------------------------------------ dashboards
@api_bp.route("/dashboards/hr")
@api_roles(ROLE_HR)
def dashboard_hr():
    return jsonify(DashboardController().apply_filter(request.args.get("source", "historical"),
                                                      request.args.get("department") or None))


@api_bp.route("/dashboards/employee")
@api_roles(ROLE_EMPLOYEE)
def dashboard_employee():
    return jsonify(DashboardController().employee_dashboard(g.api_user["id"]))


# --------------------------------------------------------------- reports
@api_bp.route("/reports")
@api_roles(ROLE_HR, ROLE_EMPLOYEE)
def reports_list():
    return jsonify({"reports": ReportController().list_reports(g.api_user["id"])})


@api_bp.route("/reports", methods=["POST"])
@api_roles(ROLE_HR, ROLE_EMPLOYEE)
def reports_generate():
    body = _json()
    result = ReportController().request_report(body.get("report_type"), g.api_user["id"],
                                               analysis_result_id=body.get("analysis_result_id"))
    if not result.success and result.message.startswith("Only"):
        return jsonify(result.to_dict()), 403
    return _from_result(result, 201)


@api_bp.route("/reports/<int:report_id>/download")
@api_roles(ROLE_HR, ROLE_EMPLOYEE)
def reports_download(report_id: int):
    path, problem = ReportController().report_for_download(report_id, g.api_user["id"])
    if path is None:
        return _error("Report not found." if problem == "not_found" else "Forbidden for your role.",
                      404 if problem == "not_found" else 403)
    return send_file(path, mimetype="application/pdf", as_attachment=True, download_name=path.name)



# ------------------------------------------------ Phase 11: distinctive features
@api_bp.route("/questions")
@api_roles(ROLE_HR)
def questions_list():
    return jsonify({"questions": AnalysisController().list_questions()})


@api_bp.route("/questions/<question_id>", methods=["POST"])
@api_roles(ROLE_HR)
def questions_ask(question_id: str):
    body = _json()
    result = AnalysisController().ask_research_question(question_id, body.get("source", "historical"),
                                                        body.get("filters") or {}, g.api_user["id"],
                                                        survey_period=body.get("survey_period"))
    return _from_result(result, 201)


@api_bp.route("/benchmark")
@api_roles(ROLE_HR)
def benchmark():
    return jsonify(AnalysisController().compare_with_benchmark(request.args.get("survey_period")))


@api_bp.route("/hotspots")
@api_roles(ROLE_HR)
def hotspots():
    return jsonify(AnalysisController().wellbeing_hotspots(request.args.get("source", "historical"),
                                                           request.args.get("survey_period")))


@api_bp.route("/analyses/<int:result_id>/reproduce", methods=["POST"])
@api_roles(ROLE_HR)
def analyses_reproduce(result_id: int):
    return _from_result(AnalysisController().reproduce_analysis(result_id))


@api_bp.route("/methodology")
@api_roles(ROLE_EMPLOYEE, ROLE_HR, ROLE_ADMIN)
def methodology():
    return jsonify(HelpController().view_methodology(g.api_user["role"]))
