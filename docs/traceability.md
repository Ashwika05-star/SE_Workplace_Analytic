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

## Phase 2 — Admin module (Section 13)

All routes are `@role_required("admin")`; controller = `AdminController` (controllers/admin_controller.py).

| Use case | Route (boundary) | Template | Controller method (control) | Model (entity) / store | Tests (tests/test_admin.py) |
|---|---|---|---|---|---|
| View admin dashboard (live counts) | `GET /admin/dashboard` | admin/dashboard.html | `dashboard_summary` | `User`, `Department`, `EmployeeDataset`, `BackupRecord` | test_dashboard_counts_come_from_database |
| Manage users — list | `GET /admin/users` | admin/users.html | `manage_users` | `User` (D1) | test_admin_pages_load_for_admin |
| Manage users — create (HR/admin) | `GET/POST /admin/users/new` | admin/user_form.html | `create_user` | `User` | test_create_hr_user_can_log_in, test_create_user_duplicate_*, test_admin_cannot_create_employee_accounts |
| Manage users — edit role/name/email | `GET/POST /admin/users/<id>/edit` | admin/user_form.html | `update_user` | `User`, `Employee` | test_edit_user_role_hr_to_admin, test_admin_cannot_change_own_role, test_linked_employee_role_cannot_change, test_unlinked_user_cannot_become_employee |
| Manage users — activate/deactivate | `POST /admin/users/<id>/toggle-active` | admin/users.html | `set_user_active` | `User.is_active` | test_deactivate_blocks_login_and_reactivate_restores_it, test_admin_cannot_deactivate_self |
| Manage users — reset password | `GET/POST /admin/users/<id>/reset-password` | admin/user_form.html | `reset_password` | `User.password_hash` | test_reset_password |
| Manage departments — list | `GET /admin/departments` | admin/departments.html | `manage_departments` | `Department`, `Employee` (D1) | test_admin_pages_load_for_admin |
| Manage departments — create/edit | `GET/POST /admin/departments/new`, `/<id>/edit` | admin/department_form.html | `create_department`, `update_department` | `Department` | test_create_department, test_duplicate_department_name_rejected_case_insensitive, test_edit_department |
| Manage departments — delete (blocked if employees) | `POST /admin/departments/<id>/delete` | admin/departments.html | `delete_department` | `Department`, `Employee` | test_delete_empty_department, test_cannot_delete_department_with_employees |
| Configure system | `GET/POST /admin/settings` | admin/settings.html | `get_settings`, `configure_system` | `SystemSetting` (D1) | test_settings_saved, test_invalid_settings_rejected_and_nothing_saved |
| Back up database | `GET/POST /admin/backups` | admin/backups.html | `backup_database`, `list_backups` | `BackupRecord`; file in `backups/` | test_backup_creates_valid_sqlite_file_and_record |
| Restore database (from list) | `POST /admin/backups/<id>/restore` | admin/backups.html | `backup_path_is_safe`, `restore_database` → `validate_backup_file` → `backup_database` (safety) | whole database | test_backup_restore_round_trip, test_restore_refuses_file_outside_backups_folder |
| Restore database (upload) | `POST /admin/backups/restore-upload` | admin/backups.html | `save_uploaded_backup`, `restore_database` | whole database | test_restore_upload_of_valid_backup, test_restore_rejects_* |
| View repository | `GET /admin/repository` | admin/repository.html | `repository_stats` (datasets, table row counts, `PRAGMA integrity_check`) | `EmployeeDataset` (D3), all tables | test_repository_shows_counts_and_integrity, test_repository_empty_state |
| Archive dataset | `POST /admin/repository/datasets/<id>/archive` | admin/repository.html | `archive_dataset` | `EmployeeDataset` | test_archive_dataset |
| Delete dataset (blocked if analyses use it) | `POST /admin/repository/datasets/<id>/delete` | admin/repository.html | `delete_dataset` | `EmployeeDataset`, `EmployeeRecord` (cascade), `AnalysisResult` | test_delete_dataset_cascades_records_and_removes_raw_file, test_cannot_delete_dataset_used_by_analysis |
| Access control | all `/admin/*` routes | errors/403.html | `role_required("admin")` | `User.role` | test_admin_pages_forbidden_for_other_roles, test_admin_actions_forbidden_for_other_roles, test_admin_cannot_open_hr_pages |

## Phase 3 — Dataset management (Section 7, sequence diagram 3 corrected)

All routes are `@role_required("hr")`; controller = `DatasetController` (controllers/dataset_controller.py);
pure validation/cleaning rules in `utils/dataset_validation.py` (pandas only, no Flask/DB).

| Use case / diagram message | Route (boundary) | Template | Controller method (control) | Logic / model | Tests (tests/test_datasets.py) |
|---|---|---|---|---|---|
| List datasets | `GET /hr/datasets` | hr/datasets.html | `list_datasets` | `EmployeeDataset` (D3) | test_dataset_pages_are_hr_only |
| uploadDataset | `GET/POST /hr/datasets/upload` | hr/dataset_upload.html | `upload_dataset` (raw file saved unchanged to `uploads/`) | `EmployeeDataset` status `uploaded` | test_upload_saves_raw_file_unchanged, test_upload_rejects_non_csv |
| validateDataset (read-only) | called by upload | hr/dataset_detail.html | `validate_dataset` | `read_csv`, `validate_dataframe` → `validation_report` JSON; status `validated` or rejected | test_valid_sample_passes_every_check, test_missing_columns_is_fatal, test_zero_data_rows_is_fatal, test_unparseable_file_is_fatal, test_missing_values_check_reports_rows_and_counts, test_duplicate_checks, test_invalid_value_checks_each_find_their_row, test_constant_column_warning, test_validation_is_read_only |
| Show validation summary / reject fatal | `GET /hr/datasets/<id>` | hr/dataset_detail.html | `get_dataset` | — | test_fatal_upload_is_rejected_and_cannot_be_cleaned, test_detail_page_shows_problems_for_each_bad_fixture |
| cleanDataset(options) (preview + log) | `POST /hr/datasets/<id>/clean` | hr/dataset_detail.html | `clean_dataset` | `clean_dataframe` → `cleaning_log` JSON | test_cleaning_options_and_log, test_cleaning_without_options_changes_nothing, test_duplicate_cleaning_keeps_first_occurrence, test_no_imputation_missing_values_are_never_filled, test_unknown_cleaning_option_rejected |
| HR confirms → storeDataset | `POST /hr/datasets/<id>/store` | hr/dataset_detail.html | `store_dataset` (one transaction) | `to_records` → `EmployeeRecord` (D3); status `cleaned` | test_full_workflow_clean_store_activate, test_ibm_dataset_imports |
| setActiveDataset | `POST /hr/datasets/<id>/activate` | hr/dataset_detail.html | `set_active_dataset` | `EmployeeDataset.is_active` (partial unique index) | test_only_one_dataset_active, test_cannot_activate_unstored_dataset |

## Phase 4 — Analysis engine (Sections 8–10, DFD Level 2 process 4)

`analysis/` is pure Python (pandas/NumPy/SciPy, no Flask/DB — enforced by tests/test_conventions.py).
Controller = `AnalysisController` (controllers/analysis_controller.py). HTML pages come in Phase 5;
in this phase the engine is used by `scripts/run_analysis.py` and the tests.

| DFD step / use case | Controller method | Analysis class / method | Store | Tests |
|---|---|---|---|---|
| 4.1 Select analysis | `start_analysis(type, source, filters)` | `ANALYSIS_CLASSES[type]` | — | test_controller_historical_run_is_saved |
| 4.2 Prepare data | `prepare_analysis_data(source, filters)` | `analysis.filters.apply_filters` | D3 `employee_records` (historical) or D2 `wellbeing_surveys` + D1 `employees` (survey) — never combined | test_controller_survey_source_never_mixes_with_historical, test_filters, test_controller_uses_settings_and_filters |
| 4.3 Perform analysis (descriptive) | — | `Analysis.run` → `calculate_metrics` (template method); `StatisticalAnalysis.generate_descriptive_statistics`, `cronbach_alpha`, `generate_correlation_matrix` | — | test_descriptives_match_hand_computed_values, test_cronbach_alpha_known_example, test_attrition_rate, test_wellbeing_metrics_and_wbi |
| 4.4 Statistical analysis | — | `analyze_relationships`; `StatisticalAnalysis.select_test`, `test_significance`, `apply_correction`, `apply_family_correction`, `identify_relationship` | — | test_select_test_per_variable_pair, test_spearman_matches_scipy, test_mann_whitney_matches_scipy_and_rank_biserial, test_chi_square_*, test_fisher_exact_when_expected_counts_small, test_benjamini_hochberg_*, test_min_sample_size_gives_descriptives_only |
| 4.5 Generate insights + save | `save_analysis_result` | `generate_insights`; `analysis/insights.py` (`describe_test_result`, `group_rate_sentence`, `ranking_sentence`, `check_language`, `CAUSATION_NOTE`) | D4 `analysis_results` | test_generated_insights_never_contain_causal_words, test_non_significant_result_still_produces_an_insight |
| Well-being analysis | | `WellBeingAnalysis` | | test_wellbeing_metrics_and_wbi, test_low_alpha_produces_note |
| Performance analysis | | `PerformanceAnalysis` (2-value rating → Mann-Whitney + Spearman; PercentSalaryHike validation) | | test_performance_two_values_uses_mann_whitney_and_spearman |
| Attrition analysis | | `AttritionAnalysis` | | test_attrition_rate, test_attrition_rate_by_level |
| Correlation analysis | | `CorrelationAnalysis` (Spearman matrix; attrition excluded) | | test_correlation_matrix_symmetry_and_diagonal |
| Compare departments | | `DepartmentComparison` (chi-square Department × Attrition, Cramér's V) | | test_department_comparison_hides_small_survey_groups |
| Charts | | `Visualization.generate_graph` (THEME) | | test_every_analysis_returns_plain_json_with_note_last |
| Research export | `scripts/run_analysis.py` | all classes | `research_outputs/*.csv` | (run manually) |

## Phase 5 — HR analysis pages (Section 10)

All routes `@role_required("hr")`; controller = `AnalysisController`; analysis classes from Phase 4.

| Use case | Route (boundary) | Template | Controller method | Analysis / model | Tests (tests/test_analysis_pages.py) |
|---|---|---|---|---|---|
| Choose analysis (DFD 4.1) | `GET /hr/analysis` | hr/analysis_index.html | `list_results`, `filter_options` | `ANALYSIS_CLASSES`, `ANALYSIS_DESCRIPTIONS` | test_analysis_index_lists_all_types |
| Select source + filters, run | `GET/POST /hr/analysis/<type>` | hr/analysis_form.html | `start_analysis` → `prepare_analysis_data` → `save_analysis_result` | WellBeingAnalysis / PerformanceAnalysis / AttritionAnalysis / CorrelationAnalysis / DepartmentComparison; `AnalysisResult` (D4) | test_each_analysis_runs_and_renders, test_filters_are_applied_and_recorded, test_survey_source_runs_separately, test_no_active_dataset_message |
| View result (charts, tables, insights) | `GET /hr/analysis/results/<id>` | hr/analysis_result.html + hr/analysis/_<type>.html | `get_result` | `Visualization` figures rendered by static/js/charts.js | test_attrition_page_shows_rates_tests_and_reasons |
| Saved results history | `GET /hr/analysis/results` | hr/analysis_results.html | `list_results` | `AnalysisResult` | test_results_history_and_404 |
| Access control | all `/hr/analysis*` | errors/403.html | `role_required("hr")` | — | test_analysis_pages_are_hr_only |

## Phase 6 — HR dashboard + employee management (Section 11 HR part)

| Use case | Route (boundary) | Template | Controller method (control) | Model / analysis | Tests (tests/test_dashboard_employees.py) |
|---|---|---|---|---|---|
| View HR dashboard (source switch) | `GET /hr/dashboard?source=` | hr/dashboard.html | `DashboardController.load_dashboard` | `analysis/dashboard.py` `compute_kpis`, `dashboard_charts`, `attrition_by_department`; D3 or D2 | test_dashboard_kpis_match_hand_computed_values, test_dashboard_shows_kpis_and_charts, test_dashboard_empty_state_without_dataset, test_dashboard_survey_source_and_privacy, test_dashboard_survey_hidden_below_min_group_size |
| Filter dashboard | `GET /hr/dashboard?department=` | hr/dashboard.html | `DashboardController.apply_filter` | `analysis.filters` | test_dashboard_department_filter |
| List employees | `GET /hr/employees` | hr/employees.html | `EmployeeController.list_employees` | `Employee` (D1) | test_hr_pages_forbidden_for_other_roles |
| Add employee (generates code) | `GET/POST /hr/employees/new` | hr/employee_form.html | `add_employee` | `Employee.next_employee_code` | test_add_employee_generates_code_that_can_register, test_add_employee_validation |
| View employee details | `GET /hr/employees/<id>` | hr/employee_detail.html | `view_employee_details` | `Employee`, `User`, `WellBeingSurvey` (periods only), `PerformanceReview` | test_employee_detail_hides_individual_survey_answers |
| Update employee (incl. mark left) | `GET/POST /hr/employees/<id>/edit` | hr/employee_form.html | `update_employee` | `Employee` | test_update_employee_mark_left_requires_exit_date |
| Delete employee | `POST /hr/employees/<id>/delete` | hr/employee_detail.html | `delete_employee` | `Employee` | test_delete_only_unused_employee_records |
| Add performance review | `POST /hr/employees/<id>/reviews` | hr/employee_detail.html | `add_performance_review` | `PerformanceReview` (D2) | test_add_performance_review_and_duplicate_period |
| Feedback inbox | `GET /hr/feedback`, `POST /hr/feedback/<id>/reviewed` | hr/feedback.html | `list_feedback`, `mark_feedback_reviewed` | `EmployeeFeedback` (D2) | test_feedback_inbox_mark_reviewed |

## Phase 7 — Employee module (Sections 8, 11 employee part)

All routes `@role_required("employee")` and use only the logged-in user's own record (no ids in URLs).

| Use case / diagram message | Route (boundary) | Template | Controller method (control) | Model | Tests (tests/test_employee_module.py) |
|---|---|---|---|---|---|
| requestSurvey / getSurveyItems | `GET /employee/survey` | employee/survey.html | `SurveyController.request_survey`, `get_survey_items` | `SystemSetting` (`survey_open`, `current_survey_period`), `analysis.variables.SURVEY_QUESTIONS` | test_survey_page_shows_fixed_questions_with_scale_labels, test_survey_closed_when_setting_off, test_employee_who_left_cannot_answer |
| submitSurvey → validateResponses → storeSurveyResponse → calculateWellbeingScore | `POST /employee/survey` | employee/survey.html | `submit_survey`, `validate_responses`, `store_survey_response`, `calculate_wellbeing_score` | `WellBeingSurvey` (D2, UNIQUE employee+period) | test_submit_survey_stores_response_and_reports_wbi, test_survey_only_once_per_period, test_invalid_or_missing_answers_rejected, test_validate_responses_unit |
| submitFeedback | `GET/POST /employee/feedback` | employee/feedback.html | `submit_feedback`, `my_feedback` | `EmployeeFeedback` (D2) | test_feedback_submitted_and_visible_to_hr, test_feedback_validation |
| View own dashboard | `GET /employee/dashboard` | employee/dashboard.html | `DashboardController.employee_dashboard` | `WellBeingSurvey`, `PerformanceReview`, `Visualization` (history chart) | test_dashboard_before_and_after_survey, test_organisation_averages_hidden_below_min_group_size, test_organisation_averages_shown_with_enough_responses, test_dashboard_shows_only_own_data |
| View performance summary | `GET /employee/performance` | employee/performance.html | `DashboardController.employee_dashboard` | `PerformanceReview` | test_performance_summary |
| Access control | all `/employee/*` | errors/403.html | `role_required("employee")` | — | test_employee_pages_are_employee_only |

## Phase 8 — Reports (Section 12)

Controller = `ReportController` (controllers/report_controller.py); PDF builders in `reports/` (ReportLab +
Matplotlib, no Flask/DB): `pdf_builder.py`, `static_charts.py`, `hr_report.py`, `employee_report.py`.

| Use case / diagram message | Route (boundary) | Template | Controller method | Builder / model | Tests (tests/test_reports.py) |
|---|---|---|---|---|---|
| requestReport (HR analysis) | `POST /hr/analysis/results/<id>/report` | hr/analysis_result.html (button) | `request_report("hr_analysis")` → `compile_results_and_insights` → `save_report_record` | `build_hr_report`, `render_chart`; `Report` (D5) | test_compile_results_and_insights_contains_required_sections, test_hr_report_pdf_generated_and_recorded, test_hr_report_for_every_analysis_type, test_limitations_mention_limited_performance_variance, test_survey_source_report |
| List / download HR reports | `GET /hr/reports`, `GET /hr/reports/<id>/download` | hr/reports.html | `list_reports`, `report_for_download` | `Report` | test_reports_page_lists_hr_reports, test_hr_report_downloads_are_hr_only, test_missing_report_is_404 |
| Personal report (employee) | `POST /employee/report`, `GET /employee/reports/<id>/download` | employee/dashboard.html (button + list) | `request_report("employee_personal")`, `report_for_download` | `build_employee_report`; `Report` | test_employee_personal_report, test_employee_cannot_access_another_employees_report, test_employee_cannot_generate_hr_report |

## Phase 9 — Hardening

| Item | Where | Tests (tests/test_hardening.py unless noted) |
|---|---|---|
| Stratified analysis (attrition test within each Job Level, separate correction family) | `AttritionAnalysis.run` / `stratify_by_job_level`; `AnalysisController.start_analysis(stratify_factor=…)`; form field on the attrition page; table in hr/analysis/_attrition.html and in the HR PDF | test_stratified_attrition_by_job_level, test_stratified_groups_too_small_are_insufficient, test_stratify_option_ignored_for_other_analyses |
| No dataset | analysis pages, dashboard empty state, archived dataset no longer active | test_every_analysis_without_dataset_gives_message_not_error, test_archived_active_dataset_is_no_longer_used, test_analysis_pages_load_without_any_data |
| No surveys | survey-source analyses (n = 0), dashboard, employee dashboard, reports from empty results | test_survey_source_without_responses, test_dashboard_survey_source_without_responses, test_employee_dashboard_without_surveys_or_reviews, test_report_from_an_empty_result |
| Empty / impossible filters, unavailable filters, invalid source | `analysis.filters`, `AnalysisForm` | test_empty_filters_use_all_rows, test_filters_that_match_nothing, test_survey_filters_not_available_are_reported, test_invalid_source_is_rejected_by_the_form |
| Welch t not computed when a group has no spread | `StatisticalAnalysis._mann_whitney` | full suite runs with RuntimeWarning/DeprecationWarning as errors |
| Conventions (API-ready controllers, redesign-ready UI, pure analysis package) | whole codebase | tests/test_conventions.py |

## Summary: use case → route → controller → model → analysis method

| Actor | Use case | Route | Controller | Model (store) | Analysis / builder |
|---|---|---|---|---|---|
| All | Log in / out / register | `/login`, `/logout`, `/register` | AuthenticationController | User, Employee (D1) | — |
| Admin | Manage users, departments, settings | `/admin/users…`, `/admin/departments…`, `/admin/settings` | AdminController | User, Department, SystemSetting (D1) | — |
| Admin | Backup / restore / repository | `/admin/backups…`, `/admin/repository…` | AdminController | BackupRecord, EmployeeDataset, all tables | — |
| HR | Import, validate, clean, store, activate dataset | `/hr/datasets…` | DatasetController | EmployeeDataset, EmployeeRecord (D3) | utils/dataset_validation |
| HR | Run analyses (5 types, 2 sources, filters, stratification) | `/hr/analysis/<type>`, `/hr/analysis/results/<id>` | AnalysisController | AnalysisResult (D4) | Analysis subclasses, StatisticalAnalysis, insights, Visualization |
| HR | Dashboard | `/hr/dashboard` | DashboardController | D3 / D2 | analysis/dashboard |
| HR | Manage employees, reviews, feedback inbox | `/hr/employees…`, `/hr/feedback…` | EmployeeController | Employee (D1), PerformanceReview, EmployeeFeedback (D2) | — |
| HR | Generate / download analysis report | `/hr/analysis/results/<id>/report`, `/hr/reports…` | ReportController | Report (D5) | reports/hr_report, static_charts |
| Employee | Survey, feedback | `/employee/survey`, `/employee/feedback` | SurveyController | WellBeingSurvey, EmployeeFeedback (D2) | — |
| Employee | Own dashboard, performance | `/employee/dashboard`, `/employee/performance` | DashboardController | WellBeingSurvey, PerformanceReview | Visualization |
| Employee | Personal report | `/employee/report`, `/employee/reports/<id>/download` | ReportController | Report (D5) | reports/employee_report |
| HR | Ask a research question (wizard) | `/hr/questions…` | AnalysisController | AnalysisResult `question` (D4) | QuestionAnalysis |
| HR | Compare live survey with the IBM benchmark | `/hr/benchmark` | AnalysisController | D2 + D3 (separate samples) | analysis/benchmark |
| HR | View well-being hotspots | `/hr/hotspots` | AnalysisController | D3 or D2 | analysis/hotspots |
| HR | Reproduce an analysis | `/hr/analysis/results/<id>/reproduce` | AnalysisController | AnalysisResult.fingerprint | analysis/fingerprint |
| All | View methodology & help | `/help` | HelpController | settings, D2, D3 | analysis/glossary |
| Researcher | Export results for the paper | `scripts/run_analysis.py` | AnalysisController | D3 | all analysis classes |

## Phase 10 — REST API for external frontends

Blueprint `routes/api.py` at `/api/v1` (documented in docs/api.md). It calls the same controllers as the HTML
routes; only the transport differs. Tests: tests/test_api.py.

| Module | Endpoints | Controller methods | Tests |
|---|---|---|---|
| Auth | `POST /auth/token`, `GET /auth/me` | `AuthenticationController.issue_api_token`, `verify_api_token` | test_token_login_and_me, test_token_login_rejects_bad_password_and_inactive_user, test_missing_invalid_and_expired_tokens, test_token_of_deactivated_user_stops_working, test_session_login_also_works_for_api, test_session_requests_that_change_data_need_csrf_header |
| Employees | `GET/POST /employees`, `GET/PUT/DELETE /employees/<id>`, `POST /employees/<id>/reviews`, `GET /feedback` | `EmployeeController.*` | test_employees_create_list_update_review, test_feedback_inbox_via_api |
| Surveys | `GET /surveys/current`, `POST /surveys`, `GET /surveys/mine`, `POST /feedback` | `SurveyController.*`, `DashboardController.employee_dashboard` | test_survey_status_submit_and_history |
| Datasets | `GET/POST /datasets`, `GET /datasets/<id>`, `POST /datasets/<id>/validate|clean|store|activate` | `DatasetController.*` | test_dataset_upload_clean_store_activate |
| Analyses | `GET /analyses/types`, `GET/POST /analyses`, `GET /analyses/<id>` | `AnalysisController.start_analysis`, `get_result`, `list_results`, `filter_options` | test_run_and_fetch_analysis |
| Dashboards | `GET /dashboards/hr`, `GET /dashboards/employee` | `DashboardController.apply_filter`, `employee_dashboard` | test_dashboards_return_kpis_and_chart_json |
| Reports | `GET/POST /reports`, `GET /reports/<id>/download` | `ReportController.request_report`, `list_reports`, `report_for_download` | test_reports_generate_and_download_with_access_rules |
| Cross-cutting | role blocking (401/403 JSON), JSON 404, CORS allow-list | `api_roles`, `add_cors_headers`, app error handlers | test_role_blocking, test_unknown_api_url_is_json_404, test_cors_only_for_configured_origins |

## Phase 11 — Distinctive features

Pure logic in `analysis/` (`questions.py`, `benchmark.py`, `hotspots.py`, `fingerprint.py`, `glossary.py`);
controllers return plain data; tests in tests/test_phase11.py.

| Use case | Route (boundary) | Template | Controller method | Analysis / model | Tests (tests/test_phase11.py) |
|---|---|---|---|---|---|
| Ask Research Question | `GET /hr/questions`, `GET/POST /hr/questions/<id>`; API `GET /api/v1/questions`, `POST /api/v1/questions/<id>` | hr/questions.html, hr/question_form.html, hr/analysis/_question.html (via hr/analysis_result.html) | `AnalysisController.list_questions`, `ask_research_question` → `start_analysis("question")` → `save_analysis_result` | `QuestionAnalysis` (template method), `StatisticalAnalysis.select_test`; `AnalysisResult` type `question` (D4) | test_twelve_questions_cover_the_four_themes, test_every_question_is_answered_step_by_step, test_attrition_item_question_runs_both_tests_as_one_family, test_performance_question_explains_limited_variance, test_small_sample_answer_says_not_enough_data, test_question_page_saves_and_shows_steps |
| Compare with Benchmark | `GET /hr/benchmark?survey_period=`; API `GET /api/v1/benchmark` | hr/benchmark.html | `AnalysisController.compare_with_benchmark` | `analysis.benchmark.compare_with_benchmark` (Mann-Whitney / chi-square, BH across six); D2 + D3, never merged | test_benchmark_respects_min_sample_size, test_benchmark_tests_match_scipy_and_bh, test_benchmark_hides_survey_below_min_group_size, test_benchmark_page |
| View Well-being Hotspots | `GET /hr/hotspots?source=`; API `GET /api/v1/hotspots` | hr/hotspots.html | `AnalysisController.wellbeing_hotspots` | `analysis.hotspots.hotspot_map`, `benchmark_attrition_contrast`; latest attrition `AnalysisResult` | test_hotspot_percentages_and_hidden_cells, test_hotspot_page_links_to_attrition_result, test_hotspot_survey_source_hides_small_departments |
| Reproduce Analysis | `POST /hr/analysis/results/<id>/reproduce`; API `POST /api/v1/analyses/<id>/reproduce` | hr/reproduce.html; fingerprint on hr/analysis_result.html and in the HR PDF | `AnalysisController.save_analysis_result` (fingerprint), `reproduce_analysis` | `analysis.fingerprint` (`fingerprint_inputs`, `compute_fingerprint`, `compare_results`, `compare_inputs`); `utils.version.code_version`; `AnalysisResult.fingerprint` | test_fingerprint_is_stored_and_depends_on_inputs, test_reproduce_exactly_even_after_settings_change, test_reproduce_lists_differences_when_data_changed, test_result_page_shows_fingerprint_and_reproduce, test_pdf_methodology_contains_fingerprint |
| View Methodology | `GET /help` (all roles); API `GET /api/v1/methodology` | help/methodology.html; `help_link` "?" macro next to statistics | `HelpController.view_methodology` | `analysis.glossary` | test_methodology_page_for_every_role, test_methodology_requires_login, test_result_pages_have_glossary_links |
| Schema upgrade | app start-up and after a restore | — | `app_core.migrations.upgrade_schema` (`AdminController.restore_database`) | `analysis_results` rebuilt: `question` type + `fingerprint` | test_migration_upgrades_an_old_database_and_keeps_rows |
| Access control | all Phase 11 HR pages | errors/403.html | `role_required("hr")` | — | test_phase11_hr_pages_are_hr_only, test_phase11_api_endpoints |

All eleven phases are implemented.
