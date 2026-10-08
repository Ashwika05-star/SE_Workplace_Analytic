# REST API v1

JSON API for external frontends (CLAUDE.md Phase 10). Base URL: `http://127.0.0.1:5001/api/v1`.
The Bootstrap web UI remains the primary interface; the API calls the **same controllers**, so every rule
(validation, privacy, roles, two data sources never combined) is identical.

## Conventions

- Request and response bodies are JSON (`Content-Type: application/json`), except dataset upload
  (multipart) and PDF downloads.
- Dates and times are ISO-8601 strings (`"2025-01-15"`, `"2026-10-08T07:33:29"`).
- Actions return an envelope: `{"success": true|false, "message": "...", "data": {...}}`.
- Errors: `{"error": "message"}` (or the envelope with `success: false`).

| Status | Meaning |
|---|---|
| 200 / 201 | OK / created |
| 400 | Validation failed or the action is not allowed in the current state (see `message`) |
| 401 | Not authenticated, or the token is invalid/expired/for a deactivated account |
| 403 | Authenticated, but your role may not use this endpoint (same rules as the web UI) |
| 404 | Not found |
| 413 | Upload larger than 10 MB |
| 422 | Dataset uploaded but rejected by validation (fatal problem) |

## Authentication

Two ways to authenticate:

1. **Bearer token** (for external frontends): `POST /auth/token`, then send
   `Authorization: Bearer <token>` on every request. Tokens are signed with the app's `SECRET_KEY`
   (itsdangerous) and expire after `API_TOKEN_MAX_AGE` seconds (default 8 hours). A token stops working
   immediately if the account is deactivated.
2. **Session cookie** (a browser already logged in to the web UI). Requests that change data
   (POST/PUT/DELETE) must then send the page's CSRF token in an `X-CSRFToken` header.

### CORS

Cross-origin browser access is allowed only for origins listed in the `CORS_ORIGINS` environment
variable (comma-separated), e.g. `export CORS_ORIGINS=http://localhost:3000`. Empty (default) = no
cross-origin access. Allowed request headers: `Authorization`, `Content-Type`, `X-CSRFToken`.

### `POST /auth/token` — any user

```http
POST /api/v1/auth/token
{"username": "hr", "password": "Hr@12345"}
```
```json
200 OK
{
  "token": "eyJ1aWQiOjJ9.asb58Q.SVe2…",
  "token_type": "Bearer",
  "expires_in": 28800,
  "user": {"id": 2, "username": "hr", "email": "hr@example.com", "role": "hr", "full_name": "HR Manager",
           "is_active": true, "employee_id": null, "employee_code": null,
           "created_at": "2026-10-08T07:33:28", "last_login": "2026-10-08T07:33:29"}
}
```
Wrong password → `401 {"error": "Invalid username or password."}`; deactivated → 401 with a message.

### `GET /auth/me` — any authenticated user
`{"user": {...}, "authenticated_with": "token" | "session"}`

## Employees and feedback (HR)

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/employees` | `?status=active\|left` | `{"employees": [Employee, ...]}` |
| POST | `/employees` | `full_name, department_id, job_role, job_level (1–5), date_joined` | 201 envelope; `data` = Employee with its new `employee_code` |
| GET | `/employees/<id>` | — | `{"employee", "account", "survey_periods", "reviews", "feedback_count", "current_review_period"}` (individual survey answers are never returned) |
| PUT | `/employees/<id>` | as POST + `employment_status` (`active`/`left`), `exit_date` | envelope |
| DELETE | `/employees/<id>` | — | envelope; 400 if the employee has an account, surveys, reviews, feedback or reports |
| POST | `/employees/<id>/reviews` | `review_period` (`2026-Q4`), `rating` (1–4), `comments` | 201 envelope; 400 if a review for that period exists |
| GET | `/feedback` | `?status=new\|reviewed` | `{"feedback": [...]}` |

```http
POST /api/v1/employees
Authorization: Bearer <hr token>
{"full_name": "Api Person", "department_id": 1, "job_role": "Analyst", "job_level": 2, "date_joined": "2025-01-15"}
```
```json
201 Created
{"success": true,
 "message": "Employee Api Person added with code EMP-0002. Give this code to the employee so they can register.",
 "data": {"id": 2, "employee_code": "EMP-0002", "full_name": "Api Person", "department_id": 1,
          "department_name": "Engineering", "job_role": "Analyst", "job_level": 2, "date_joined": "2025-01-15",
          "employment_status": "active", "exit_date": null, "has_account": false, "user_id": null,
          "created_at": "2026-10-08T07:33:29", "updated_at": "2026-10-08T07:33:29"}}
```

## Surveys and feedback (Employee)

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/surveys/current` | — | `{"period", "status": "open\|submitted\|closed\|unavailable", "message", "items", "response"}` |
| POST | `/surveys` | the five items (1–4) + `overtime` (0/1) | 201 envelope with the stored response and `wellbeing_index`; 400 if invalid, closed or already answered this period |
| GET | `/surveys/mine` | — | `{"surveys": [...]}` (own history) |
| POST | `/feedback` | `category` (Workload, Work environment, Management, Career development, Other), `message` (5–2000 chars) | 201 envelope |

```json
GET /api/v1/surveys/current  →  200
{"period": "2026-Q4", "status": "open", "message": null, "response": null,
 "items": [{"name": "environment_satisfaction", "label": "Environment Satisfaction", "type": "scale",
            "question": "How satisfied are you with your work environment?",
            "options": [{"value": 1, "label": "1 — Low"}, {"value": 2, "label": "2 — Medium"},
                        {"value": 3, "label": "3 — High"}, {"value": 4, "label": "4 — Very High"}]},
           "... four more items ...",
           {"name": "overtime", "type": "yes_no", "question": "Do you regularly work overtime?",
            "options": [{"value": 1, "label": "Yes"}, {"value": 0, "label": "No"}]}]}
```
```http
POST /api/v1/surveys
{"environment_satisfaction": 3, "job_satisfaction": 4, "relationship_satisfaction": 3,
 "work_life_balance": 2, "job_involvement": 3, "overtime": 0}
```
→ `201` with `"message": "Thank you. Your survey for 2026-Q4 was submitted (your Well-Being Index: 3.00)."`

## Datasets (HR) — upload → validate → clean → store → activate

| Method | Path | Body | Response |
|---|---|---|---|
| GET | `/datasets` | — | `{"datasets": [...], "cleaning_options": {key: label}}` |
| POST | `/datasets` | multipart: `file` (.csv), optional `name` | 201 envelope (validated) with `validation_report`; **422** if rejected (fatal); 400 if not a .csv |
| GET | `/datasets/<id>` | — | Dataset incl. `validation_report` and `cleaning_log` |
| POST | `/datasets/<id>/validate` | — | re-runs the read-only validation |
| POST | `/datasets/<id>/clean` | `{"options": ["normalize_text", "remove_exact_duplicates", "remove_duplicate_employee_numbers", "remove_missing", "remove_invalid"]}` | cleaning preview + log; `success: false` if problems remain (nothing stored) |
| POST | `/datasets/<id>/store` | — | stores the previewed rows in one transaction |
| POST | `/datasets/<id>/activate` | — | makes it the active historical dataset |

```bash
curl -H "Authorization: Bearer $TOKEN" -F name="IBM HR" \
     -F file=@sample_data/WA_Fn-UseC_-HR-Employee-Attrition.csv http://127.0.0.1:5001/api/v1/datasets
curl -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/json" -d '{"options": []}' \
     http://127.0.0.1:5001/api/v1/datasets/1/clean
curl -X POST -H "Authorization: Bearer $TOKEN" http://127.0.0.1:5001/api/v1/datasets/1/store
curl -X POST -H "Authorization: Bearer $TOKEN" http://127.0.0.1:5001/api/v1/datasets/1/activate
```

## Analyses (HR)

| Method | Path | Body / query | Response |
|---|---|---|---|
| GET | `/analyses/types` | — | the 5 types with descriptions, sources, filter names and the available filter values |
| GET | `/analyses` | `?limit=50` | `{"results": [...]}` (without full result bodies) |
| POST | `/analyses` | `analysis_type` (`wellbeing`, `performance`, `attrition`, `correlation`, `department`), `source` (`historical`/`survey`), optional `filters` (`department`, `gender`, `age_band` `18-29`…`60+`, `job_level` 1–5, `overtime` yes/no), `survey_period`, `stratify_factor` (attrition only) | 201 envelope; `data` = the saved result |
| GET | `/analyses/<id>` | — | the saved result: `results` (metrics, tests, charts as Plotly JSON, notes, meta) and `insights` |

```http
POST /api/v1/analyses
{"analysis_type": "attrition", "source": "historical", "filters": {"department": "Sales"}}
```
```json
201 Created
{"success": true, "message": "Attrition analysis complete (n = 14). Results saved.",
 "data": {"id": 1, "analysis_type": "attrition", "data_source": "historical", "dataset_name": "sample",
          "sample_size": 14,
          "parameters": {"alpha": 0.05, "correction_method": "benjamini_hochberg", "filters": {"department": "Sales"},
                         "min_group_size": 5, "min_sample_size": 30, "stratify_factor": null, "survey_period": null},
          "results": {"metrics": {...}, "tests": [...], "charts": [...], "notes": [...]},
          "insights": ["The observed attrition rate was 28.6% (4 of 14 employees left).", "...",
                       "These results describe associations in the selected data and do not establish causation."]}}
```
Each test in `results.tests` has: `x`, `y`, labels, `test`, `test_label`, `reason`, `statistic_name`, `statistic`,
`p_value`, `adjusted_p`, `significant`, `effect_size_name`, `effect_size`, `effect_label`, `direction`, `n`,
`status` (`ok`/`insufficient_data`), `message`, `groups`, `secondary` (Welch's t for continuous × binary), `warnings`.

## Dashboards

| Method | Path | Role | Response |
|---|---|---|---|
| GET | `/dashboards/hr?source=historical\|survey&department=` | HR | `{"source", "source_label", "dataset_name", "survey_period", "n", "filters", "departments", "empty", "empty_message", "kpis", "charts", "attrition_by_department"}` |
| GET | `/dashboards/employee` | Employee | own profile, survey status, latest scores + WBI, organisation averages (only when ≥ min group size), history, history chart, reviews, performance summary |

```json
GET /api/v1/dashboards/hr  →  200
{"source": "historical", "source_label": "Historical dataset (IBM HR, synthetic benchmark data)",
 "dataset_name": "sample", "n": 40, "filters": {}, "empty": false,
 "kpis": {"total_employees": 40, "attrition_count": 10, "attrition_rate": 25.0, "mean_job_satisfaction": 2.5,
          "mean_environment_satisfaction": 2.5, "mean_work_life_balance": 2.5, "mean_job_involvement": 2.5,
          "mean_performance_rating": 3.1},
 "charts": [{"id": "dash-attrition", "title": "Attrition distribution", "figure": {"data": [...], "layout": {...}}}, "..."],
 "attrition_by_department": [{"department": "Sales", "n": 14, "left": 4, "rate": 28.6, "hidden": false}, "..."]}
```
Chart `figure` objects are Plotly JSON and can be drawn directly with `Plotly.newPlot(el, figure.data, figure.layout)`.

## Reports

| Method | Path | Role | Body | Response |
|---|---|---|---|---|
| GET | `/reports` | HR, Employee | — | HR: HR analysis reports; Employee: own personal reports |
| POST | `/reports` | HR | `{"report_type": "hr_analysis", "analysis_result_id": 1}` | 201 envelope with the report record |
| POST | `/reports` | Employee | `{"report_type": "employee_personal"}` | 201 envelope |
| GET | `/reports/<id>/download` | owner role | — | `application/pdf`; 403 for anyone else (an employee can never download another employee's report) |

```bash
curl -H "Authorization: Bearer $TOKEN" -o report.pdf http://127.0.0.1:5001/api/v1/reports/1/download
```

## Phase 11 — distinctive features

| Method | Path | Role | Body / query | Response |
|---|---|---|---|---|
| GET | `/questions` | HR | — | `{"questions": [{"id", "theme", "text", "x", "y", "x_label", "y_label"}, ...]}` (12) |
| POST | `/questions/<id>` | HR | `source`, optional `filters`, `survey_period` | 201 envelope; `data` = saved result (`analysis_type: "question"`), `results.question`, `results.answer`, `results.what_this_does_not_mean`, `results.tests`, `fingerprint` |
| GET | `/benchmark` | HR | `?survey_period=2026-Q4` | `{"n_survey", "n_historical", "notes", "factors": [{"name", "label", "survey", "historical", "survey_mean", "historical_mean"}], "tests", "charts", "insights", "inferential"}` — two separate samples, never merged |
| GET | `/hotspots` | HR | `?source=historical|survey&survey_period=` | `{"factors", "rows": [{"department", "n", "cells": [{"factor", "n", "percent", "hidden"}]}], "figure", "contrast", "attrition_result_id", "label": "Descriptive — not a prediction."}` |
| POST | `/analyses/<id>/reproduce` | HR | — | envelope; `data` = `{"exact", "fingerprint_saved", "fingerprint_now", "fingerprint_match", "input_differences", "values_compared", "difference_count", "differences"}` |
| GET | `/methodology` | all | — | `{"full", "dataset", "survey", "settings", "tests", "glossary"}` (`full` is true for HR) |

```http
POST /api/v1/questions/q06
Authorization: Bearer <hr token>
{"source": "historical"}
```
```json
201 Created
{"success": true, "message": "Research question complete (n = 1470). Results saved.",
 "data": {"id": 14, "analysis_type": "question", "fingerprint": "3f1c…", "fingerprint_short": "3f1c9a0d52be",
          "parameters": {"question_id": "q06", "alpha": 0.05, "correction_method": "benjamini_hochberg", "...": "..."},
          "results": {"question": {"id": "q06", "text": "Is working overtime associated with leaving the organisation?"},
                      "answer": "Yes, in this data. OverTime showed a small positive association with Attrition (…)",
                      "what_this_does_not_mean": "This is an association in the selected data only. …",
                      "tests": ["..."]}}}
```
```http
POST /api/v1/analyses/14/reproduce
```
```json
200 OK
{"success": true, "message": "Reproduced exactly: same inputs, same fingerprint and identical results.",
 "data": {"exact": true, "fingerprint_match": true, "values_compared": 120, "difference_count": 0, "differences": [],
          "input_differences": [], "fingerprint_saved": "3f1c…", "fingerprint_now": "3f1c…", "result_id": 14}}
```

## Role summary

| Area | Employee | HR | Admin |
|---|---|---|---|
| `/auth/*` | ✓ | ✓ | ✓ |
| `/employees*`, `GET /feedback`, `/datasets*`, `/analyses*`, `/dashboards/hr` | 403 | ✓ | 403 |
| `/surveys*`, `POST /feedback`, `/dashboards/employee` | ✓ | 403 | 403 |
| `/reports*` | own personal reports | HR analysis reports | 403 |
| `/questions*`, `/benchmark`, `/hotspots`, `/analyses/<id>/reproduce` | 403 | ✓ | 403 |
| `/methodology` | basic | full | basic |

Admin functions (users, settings, backup) are web-UI only.
