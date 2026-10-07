# Traceability: use case → route → controller → model

Updated every phase. Layers follow the BCE pattern: boundary (route + template) →
control (controller) → entity (model).

## Phase 1 — Foundation

| Use case / diagram element | Route (boundary) | Template | Controller method (control) | Model (entity) / store | Tests |
|---|---|---|---|---|---|
| Login (sequence diagram 1) | `POST /login` (`auth.login`) | auth/login.html | `AuthenticationController.authenticate_user` → `validate_credentials` → `get_user_role` → `create_session` | `User` (D1) | test_auth.py: login success / invalid / inactive |
| Logout | `POST /logout` (`auth.logout`) | base.html (navbar form) | `AuthenticationController.logout` | — | test_logout, test_logout_requires_post |
| Register with employee code | `POST /register` (`auth.register`) | auth/register.html | `AuthenticationController.register_with_code` | `User`, `Employee` (D1) | test_register_* |
| Role-based redirect after login | `GET /` (`auth.index`) | — | `AuthenticationController.dashboard_endpoint` | `User.role` | test_root_redirects_* |
| Access control (all actors) | every non-auth route | errors/403.html | `utils.decorators.role_required` | `User.role` | test_rbac.py |
| Employee: view own dashboard (profile) | `GET /employee/dashboard` | employee/dashboard.html | `DashboardController.employee_dashboard` | `Employee`, `Department` | test_employee_dashboard_shows_only_own_profile |
| HR Manager: dashboard (account only) | `GET /hr/dashboard` | hr/dashboard.html | — | `User` | test_own_dashboard_allowed |
| Admin: dashboard (account only) | `GET /admin/dashboard` | admin/dashboard.html | — | `User` | test_own_dashboard_allowed |

### Entity classes created (class diagram, all of Section 6)

| Class | Table | Data store |
|---|---|---|
| `User` | users | D1 |
| `Department` | departments | D1 |
| `Employee` | employees | D1 |
| `SystemSetting` | system_settings | D1 |
| `WellBeingSurvey` | wellbeing_surveys | D2 |
| `EmployeeFeedback` | employee_feedback | D2 |
| `PerformanceReview` | performance_reviews | D2 |
| `EmployeeDataset` | employee_datasets | D3 |
| `EmployeeRecord` | employee_records | D3 |
| `AnalysisResult` | analysis_results | D4 |
| `Report` | reports | D5 |
| `BackupRecord` | backup_records | — |

Constraint tests: tests/test_models.py (FKs, CHECKs, UNIQUE, single active dataset).

### Not yet implemented (later phases)
Admin module (2), dataset management (3), analysis engine (4), HR analysis pages (5),
HR dashboard KPIs + employee management (6), employee survey/feedback (7), reports (8).
