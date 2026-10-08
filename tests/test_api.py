"""REST API v1 (Phase 10): auth, role blocking, CSRF/CORS, and at least one endpoint per module."""
import io
import re
from pathlib import Path

import pytest

from app_core import create_app
from app_core.extensions import db
from config import TestConfig
from models import Employee, User
from seed import seed_core
from tests.conftest import PASSWORDS, login, store_sample_dataset

DATA = Path(__file__).resolve().parent / "data"


def get_token(client, username, password=None):
    response = client.post("/api/v1/auth/token", json={"username": username,
                                                       "password": password or PASSWORDS[username]})
    assert response.status_code == 200, response.json
    return response.json["token"]


def auth(client, username):
    return {"Authorization": f"Bearer {get_token(client, username)}"}


# ------------------------------------------------------------------ auth
def test_token_login_and_me(client):
    response = client.post("/api/v1/auth/token", json={"username": "hr", "password": "Hr@12345"})
    body = response.json
    assert response.status_code == 200 and body["token_type"] == "Bearer" and body["expires_in"] > 0
    assert body["user"]["role"] == "hr" and "password_hash" not in body["user"]
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.json["user"]["username"] == "hr" and me.json["authenticated_with"] == "token"


def test_token_login_rejects_bad_password_and_inactive_user(client):
    assert client.post("/api/v1/auth/token", json={"username": "hr", "password": "wrong"}).status_code == 401
    response = client.post("/api/v1/auth/token", json={"username": "inactive", "password": PASSWORDS["inactive"]})
    assert response.status_code == 401 and "deactivated" in response.json["error"]


def test_missing_invalid_and_expired_tokens(app, client):
    assert client.get("/api/v1/auth/me").status_code == 401
    assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer nonsense"}).status_code == 401
    headers = auth(client, "hr")
    app.config["API_TOKEN_MAX_AGE"] = -1  # every existing token is now too old
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_token_of_deactivated_user_stops_working(app, client):
    headers = auth(client, "hr")
    with app.app_context():
        db.session.scalar(db.select(User).filter_by(username="hr")).is_active = False
        db.session.commit()
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401


def test_session_login_also_works_for_api(client):
    login(client, "hr")
    response = client.get("/api/v1/auth/me")
    assert response.status_code == 200 and response.json["authenticated_with"] == "session"


class CsrfOnConfig(TestConfig):
    WTF_CSRF_ENABLED = True


def test_session_requests_that_change_data_need_csrf_header():
    app = create_app(CsrfOnConfig)
    with app.app_context():
        seed_core()
    client = app.test_client()
    page = client.get("/login").data.decode()
    token = re.search(r'name="csrf_token"[^>]*value="([^"]+)"', page).group(1)
    client.post("/login", data={"username": "employee", "password": "Emp@12345", "csrf_token": token})
    body = {"category": "Workload", "message": "Session-based feedback."}
    assert client.post("/api/v1/feedback", json=body).status_code == 400  # no X-CSRFToken
    assert client.post("/api/v1/feedback", json=body, headers={"X-CSRFToken": token}).status_code == 201
    # Bearer-token requests do not need the CSRF header.
    api_token = client.post("/api/v1/auth/token", json={"username": "employee", "password": "Emp@12345"}).json["token"]
    fresh = app.test_client()
    assert fresh.post("/api/v1/feedback", json=body, headers={"Authorization": f"Bearer {api_token}"}).status_code == 201


# ------------------------------------------------------------- role rules
@pytest.mark.parametrize("username, method, url, expected", [
    ("employee", "get", "/api/v1/employees", 403),
    ("employee", "get", "/api/v1/datasets", 403),
    ("employee", "post", "/api/v1/analyses", 403),
    ("employee", "get", "/api/v1/dashboards/hr", 403),
    ("hr", "get", "/api/v1/surveys/current", 403),
    ("hr", "get", "/api/v1/dashboards/employee", 403),
    ("admin", "get", "/api/v1/employees", 403),
    ("admin", "get", "/api/v1/analyses", 403),
    ("admin", "get", "/api/v1/reports", 403),
])
def test_role_blocking(client, username, method, url, expected):
    response = getattr(client, method)(url, headers=auth(client, username), json={})
    assert response.status_code == expected and response.json["error"]


def test_unknown_api_url_is_json_404(client):
    response = client.get("/api/v1/nothing-here")
    assert response.status_code == 404 and response.json == {"error": "Not found."}


# ------------------------------------------------------------------- CORS
def test_cors_only_for_configured_origins(client):
    allowed = client.get("/api/v1/auth/me", headers={"Origin": "http://localhost:3000"})
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:3000"
    other = client.get("/api/v1/auth/me", headers={"Origin": "http://evil.example"})
    assert "Access-Control-Allow-Origin" not in other.headers
    preflight = client.options("/api/v1/employees", headers={"Origin": "http://localhost:3000",
                                                             "Access-Control-Request-Method": "POST"})
    assert preflight.status_code == 204 and "Authorization" in preflight.headers["Access-Control-Allow-Headers"]
    assert "Access-Control-Allow-Origin" not in client.get("/hr/dashboard", headers={"Origin": "http://localhost:3000"}).headers


# -------------------------------------------------------------- employees
def test_employees_create_list_update_review(app, client):
    headers = auth(client, "hr")
    with app.app_context():
        dept_id = db.session.scalar(db.select(Employee).filter_by(employee_code="EMP-0002")).department_id
    created = client.post("/api/v1/employees", headers=headers, json={
        "full_name": "Api Person", "department_id": dept_id, "job_role": "Analyst", "job_level": 2,
        "date_joined": "2025-01-15"})
    assert created.status_code == 201 and created.json["data"]["employee_code"] == "EMP-0004"
    emp_id = created.json["data"]["id"]
    assert "EMP-0004" in [e["employee_code"] for e in client.get("/api/v1/employees", headers=headers).json["employees"]]
    bad = client.post("/api/v1/employees", headers=headers, json={"full_name": "", "department_id": dept_id})
    assert bad.status_code == 400 and bad.json["data"]["errors"]
    updated = client.put(f"/api/v1/employees/{emp_id}", headers=headers, json={
        "full_name": "Api Person", "department_id": dept_id, "job_role": "Lead", "job_level": 3,
        "date_joined": "2025-01-15", "employment_status": "active"})
    assert updated.status_code == 200 and updated.json["data"]["job_role"] == "Lead"
    review = client.post(f"/api/v1/employees/{emp_id}/reviews", headers=headers,
                         json={"review_period": "2026-Q3", "rating": 4})
    assert review.status_code == 201
    details = client.get(f"/api/v1/employees/{emp_id}", headers=headers).json
    assert details["reviews"][0]["rating"] == 4
    assert client.get("/api/v1/employees/9999", headers=headers).status_code == 404
    assert client.delete("/api/v1/employees/9999", headers=headers).status_code == 404


# ---------------------------------------------------------------- surveys
def test_survey_status_submit_and_history(app, client):
    headers = auth(client, "employee")
    status = client.get("/api/v1/surveys/current", headers=headers).json
    assert status["status"] == "open" and len(status["items"]) == 6
    answers = {"environment_satisfaction": 3, "job_satisfaction": 3, "relationship_satisfaction": 3,
               "work_life_balance": 3, "job_involvement": 3, "overtime": 0}
    created = client.post("/api/v1/surveys", headers=headers, json=answers)
    assert created.status_code == 201 and created.json["data"]["wellbeing_index"] == 3.0
    assert client.post("/api/v1/surveys", headers=headers, json=answers).status_code == 400  # once per period
    assert client.post("/api/v1/surveys", headers=headers, json={**answers, "job_satisfaction": 9}).status_code == 400
    assert len(client.get("/api/v1/surveys/mine", headers=headers).json["surveys"]) == 1


# --------------------------------------------------------------- datasets
def test_dataset_upload_clean_store_activate(app, client):
    headers = auth(client, "hr")
    upload = client.post("/api/v1/datasets", headers=headers, content_type="multipart/form-data",
                         data={"name": "api upload", "file": (io.BytesIO((DATA / "invalid_values.csv").read_bytes()),
                                                              "invalid_values.csv")})
    assert upload.status_code == 201
    dataset_id = upload.json["data"]["id"]
    assert upload.json["data"]["validation_report"]["summary"]["fail"] == 4
    clean = client.post(f"/api/v1/datasets/{dataset_id}/clean", headers=headers,
                        json={"options": ["normalize_text", "remove_invalid"]})
    assert clean.status_code == 200 and clean.json["data"]["cleaning_log"]["rows_after"] == 6
    assert client.post(f"/api/v1/datasets/{dataset_id}/store", headers=headers).json["message"] == "6 records stored."
    assert client.post(f"/api/v1/datasets/{dataset_id}/activate", headers=headers).status_code == 200
    rejected = client.post("/api/v1/datasets", headers=headers, content_type="multipart/form-data",
                           data={"file": (io.BytesIO((DATA / "missing_columns.csv").read_bytes()), "m.csv")})
    assert rejected.status_code == 422 and rejected.json["data"]["validation_report"]["fatal"]
    not_csv = client.post("/api/v1/datasets", headers=headers, content_type="multipart/form-data",
                          data={"file": (io.BytesIO(b"x"), "notes.txt")})
    assert not_csv.status_code == 400


# --------------------------------------------------------------- analyses
def test_run_and_fetch_analysis(app, client):
    store_sample_dataset(app)
    headers = auth(client, "hr")
    assert len(client.get("/api/v1/analyses/types", headers=headers).json["types"]) == 5
    run = client.post("/api/v1/analyses", headers=headers, json={
        "analysis_type": "attrition", "source": "historical", "filters": {"department": "Sales"}})
    assert run.status_code == 201
    saved = run.json["data"]
    assert saved["data_source"] == "historical" and saved["sample_size"] == 14
    assert saved["insights"][-1].startswith("These results describe associations")
    fetched = client.get(f"/api/v1/analyses/{saved['id']}", headers=headers).json
    assert fetched["results"]["metrics"]["attrition"]["n"] == 14
    assert client.post("/api/v1/analyses", headers=headers, json={"analysis_type": "magic"}).status_code == 400
    assert client.get("/api/v1/analyses/9999", headers=headers).status_code == 404


# ------------------------------------------------------------- dashboards
def test_dashboards_return_kpis_and_chart_json(app, client):
    store_sample_dataset(app)
    hr = client.get("/api/v1/dashboards/hr", headers=auth(client, "hr")).json
    assert hr["kpis"]["total_employees"] == 40 and hr["kpis"]["attrition_rate"] == 25.0
    assert {c["id"] for c in hr["charts"]} == {"dash-attrition", "dash-satisfaction", "dash-department"}
    assert "data" in hr["charts"][0]["figure"]
    employee = client.get("/api/v1/dashboards/employee", headers=auth(client, "employee")).json
    assert employee["employee"]["employee_code"] == "EMP-0001" and employee["survey"]["status"] == "open"


# ---------------------------------------------------------------- reports
def test_reports_generate_and_download_with_access_rules(app, client):
    _, hr_id = store_sample_dataset(app)
    hr_headers = auth(client, "hr")
    run = client.post("/api/v1/analyses", headers=hr_headers, json={"analysis_type": "attrition"}).json["data"]
    report = client.post("/api/v1/reports", headers=hr_headers,
                         json={"report_type": "hr_analysis", "analysis_result_id": run["id"]})
    assert report.status_code == 201
    download = client.get(f"/api/v1/reports/{report.json['data']['id']}/download", headers=hr_headers)
    assert download.status_code == 200 and download.data.startswith(b"%PDF")
    download.close()
    emp_headers = auth(client, "employee")
    personal = client.post("/api/v1/reports", headers=emp_headers, json={"report_type": "employee_personal"})
    assert personal.status_code == 201
    # Employee cannot download the HR report, HR cannot download the personal one.
    assert client.get(f"/api/v1/reports/{report.json['data']['id']}/download", headers=emp_headers).status_code == 403
    assert client.get(f"/api/v1/reports/{personal.json['data']['id']}/download", headers=hr_headers).status_code == 403
    # Employee cannot generate an HR analysis report.
    assert client.post("/api/v1/reports", headers=emp_headers,
                       json={"report_type": "hr_analysis", "analysis_result_id": run["id"]}).status_code == 403
    assert [r["report_type"] for r in client.get("/api/v1/reports", headers=emp_headers).json["reports"]] == [
        "employee_personal"]


def test_feedback_inbox_via_api(client):
    emp = auth(client, "employee")
    assert client.post("/api/v1/feedback", headers=emp, json={"category": "Other", "message": "Hello via API"}).status_code == 201
    inbox = client.get("/api/v1/feedback", headers=auth(client, "hr")).json["feedback"]
    assert inbox[0]["message"] == "Hello via API"
