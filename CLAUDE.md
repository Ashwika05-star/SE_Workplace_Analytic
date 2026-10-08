# CLAUDE.md — Employee Performance and Workplace Analytics System

This file is the specification for this project. Read it fully before doing anything.
It is a university Software Engineering project that will also become a research paper.

Research objective: *To analyze how workplace well-being factors are associated with
employee performance and attrition.*

---

## 0. NON-NEGOTIABLE RULES

1. **No AI/ML of any kind.** No machine learning, no predictive models, no LLM calls,
   no chatbots, no scikit-learn, no XGBoost. Conventional statistics only (pandas, NumPy, SciPy).
2. **Never hard-code results.** Every number, chart and sentence shown to a user must be
   computed from data in the database at request time. No placeholder numbers, no fake charts,
   no dummy buttons. If a feature is not built yet, it must not appear in the UI.
3. **Association, never causation.** Generated text must use "associated with", "related to",
   "showed a relationship with". The words *cause, causes, caused, leads to, results in, drives,
   impact, effect of X on Y* must never appear in generated insights (a test enforces this).
4. **Report non-significant results honestly.** A non-significant result still produces an insight.
5. **Two data sources, never merged.**
   - *Historical dataset*: the imported IBM HR CSV (synthetic benchmark data, 1470 rows).
   - *Live survey data*: responses submitted by employees in this application.
   Every analysis records which source it used. They are never combined into one sample.
6. **Never silently modify data.** Validation is read-only. Cleaning only happens after the
   HR Manager chooses options, and every change is logged and shown.
7. **Keep it simple.** Flask + SQLite monolith. No React, Node, Docker, cloud, microservices,
   Celery, Redis, email/SMTP, or extra user roles. Do not add features not listed here.

## 1. HOW TO WORK ON THIS PROJECT

- Build **one phase at a time** (Section 15). Never start the next phase unless asked.
- At the end of each phase: run `pytest`, start the app, fix all errors, then give the user
  a short summary: files created, how to run, what to click to verify, which diagram
  elements were implemented.
- The user is a student who must explain this code in a viva. After each phase, explain any
  non-obvious design or statistics decision in simple language.
- Use git: suggest a commit message at the end of each phase.
- Keep names consistent with the UML diagrams (Section 4). Do not rename classes/methods
  listed there.
- Maintain `docs/traceability.md` (use case → route → controller → model → analysis method).
  Update it every phase.
- At the end of every phase: update PROGRESS.md (status, date, test count, what was built,
  any deviations from the spec), commit locally with the message 'Phase N: <short description>',
  and create a git tag 'phase-N'. At the start of every new session, read PROGRESS.md and the
  git log to know which phase is next.
- Controllers and analysis classes must return plain Python data (dicts/lists), never HTML, so
  every feature can also be served by a JSON API. Routes only convert controller output to HTML
  or JSON.

## 2. TECHNOLOGY STACK

| Concern | Choice |
|---|---|
| Language | Python 3.10+ |
| Web | Flask 3.x, Blueprints, application factory |
| ORM / DB | Flask-SQLAlchemy 3.x, SQLite (`instance/app.db`) |
| Auth | Flask-Login; passwords hashed with `werkzeug.security` |
| Forms / CSRF | Flask-WTF (CSRF on every POST form) |
| Analysis | pandas, NumPy, SciPy (`scipy.stats`) |
| Web charts | Plotly (Python builds figure JSON; `plotly.min.js` served locally from `static/vendor/`) |
| PDF charts | Matplotlib (Agg backend) |
| PDF | ReportLab |
| Frontend | Jinja2 templates, Bootstrap 5 (served locally from `static/vendor/`), small vanilla JS |
| Tests | pytest |

All frontend assets must be local so the demo works offline.
`requirements.txt` uses `>=` minimum versions.

## 3. FOLDER STRUCTURE

```
project/
├── app.py                  # entry point: from app_core import create_app; app.run(debug=True)
├── config.py               # Config, TestConfig (in-memory SQLite, CSRF disabled)
├── seed.py                 # creates demo accounts + departments; --demo-data adds labeled sample survey data
├── requirements.txt
├── README.md
├── CLAUDE.md
├── app_core/               # __init__.py (create_app), extensions.py (db, login_manager, csrf)
├── models/                 # SQLAlchemy entity classes (Section 6)
├── controllers/            # control classes from the sequence diagrams (business logic)
├── routes/                 # Flask blueprints: auth, employee, hr, admin, api
├── analysis/               # analysis classes + statistics engine (no Flask, no DB imports)
├── reports/                # pdf_builder.py, static_charts.py, hr_report.py, employee_report.py
├── forms/                  # WTForms classes
├── utils/                  # decorators.py (role_required), helpers
├── templates/              # base.html + auth/ employee/ hr/ admin/ partials/
├── static/                 # css/, js/, vendor/ (bootstrap, plotly)
├── sample_data/            # WA_Fn-UseC_-HR-Employee-Attrition.csv (IBM dataset)
├── scripts/                # run_analysis.py (prints/exports research results)
├── research_outputs/       # CSV tables exported for the paper (git-ignored)
├── instance/               # app.db (git-ignored)
├── uploads/                # raw uploaded CSVs, never modified (git-ignored)
├── generated_reports/      # PDFs (git-ignored)
├── backups/                # DB backups (git-ignored)
├── docs/                   # traceability.md
└── tests/                  # conftest.py, data/*.csv fixtures, test_*.py
```

## 4. ARCHITECTURE AND DIAGRAM TRACEABILITY

Layers (each only calls the layer below it):
1. **Boundary** — `templates/` + `routes/` (read request, check role, call controller, render).
2. **Control** — `controllers/` (business logic). Class names come from the sequence diagrams.
3. **Analysis** — `analysis/` pure Python classes: take a pandas DataFrame, return dicts.
   Must not import Flask or SQLAlchemy, so they are unit-testable and usable from scripts.
4. **Entity** — `models/` SQLAlchemy classes. Class names come from the class diagram.

### Control classes (from sequence diagrams) — method names are snake_case of diagram messages

| Class | File | Key methods |
|---|---|---|
| `AuthenticationController` | controllers/authentication_controller.py | `authenticate_user`, `validate_credentials`, `get_user_role`, `create_session`, `logout`, `register_with_code` |
| `SurveyController` | controllers/survey_controller.py | `request_survey`, `get_survey_items`, `submit_survey`, `validate_responses`, `store_survey_response`, `calculate_wellbeing_score`, `submit_feedback` |
| `DatasetController` | controllers/dataset_controller.py | `upload_dataset`, `validate_dataset`, `clean_dataset(options)`, `store_dataset`, `set_active_dataset` |
| `EmployeeController` | controllers/employee_controller.py | `add_employee`, `update_employee`, `delete_employee`, `view_employee_details`, `add_performance_review` |
| `AnalysisController` | controllers/analysis_controller.py | `start_analysis(type, source, filters)`, `prepare_analysis_data`, `save_analysis_result` |
| `DashboardController` | controllers/dashboard_controller.py | `load_dashboard`, `apply_filter`, `employee_dashboard` |
| `ReportController` | controllers/report_controller.py | `request_report`, `compile_results_and_insights`, `save_report_record` |
| `AdminController` | controllers/admin_controller.py | `manage_users`, `manage_departments`, `configure_system`, `backup_database`, `restore_database`, `repository_stats` |

### Analysis classes (from class diagram)

- `Analysis` (abstract base, `analysis/base.py`): template method `run(df, settings)` →
  `calculate_metrics()` → `analyze_relationships()` → `generate_insights()`; returns a result dict.
- `WellBeingAnalysis`, `PerformanceAnalysis`, `AttritionAnalysis` (subclasses).
- `DepartmentComparison` (subclass, for Compare Departments).
- `StatisticalAnalysis` (`analysis/statistical_analysis.py`): `generate_descriptive_statistics`,
  `generate_correlation_matrix`, `select_test`, `test_significance`, `apply_correction`,
  `identify_relationship`, `cronbach_alpha`.
- `Visualization` (`analysis/visualization.py`): `generate_graph(chart_type, data)` → Plotly JSON.
- `variables.py`: the variable registry (Section 8).
- `insights.py`: rule-based sentence templates (Section 9.6).

Mapping to DFD Level 2: 4.1 Select Analysis = analysis request form + `start_analysis`;
4.2 Prepare = `prepare_analysis_data`; 4.3 Perform Analysis = `calculate_metrics` (descriptive);
4.4 Statistical Analysis = `StatisticalAnalysis` (tests, effect sizes, correction);
4.5 Generate Insights = `generate_insights` + `save_analysis_result` (D4).

Data stores: D1 = users, departments, employees, system_settings; D2 = wellbeing_surveys,
employee_feedback, performance_reviews; D3 = employee_datasets, employee_records;
D4 = analysis_results; D5 = reports.

## 5. ROLES AND ACCESS CONTROL

Roles: `employee`, `hr`, `admin`. No other actors.
- `@role_required(*roles)` decorator on every non-auth route; unauthorized → 403 page.
- Employee: only their own data. Never another employee's data.
- HR: employees, datasets, analysis, reports. Not admin pages.
- Admin: users, departments, settings, backup/restore, repository. Not HR analytics.
- Inactive users cannot log in. Session cookie HttpOnly. `SECRET_KEY` from env var with dev fallback.
- Upload limits: `.csv` only for datasets, `MAX_CONTENT_LENGTH` 10 MB, `secure_filename`.

Registration: HR creates an Employee record → system generates a unique `employee_code`
(e.g. `EMP-0001`). The employee registers with that code + username/email/password, which
links the new User (role `employee`) to that Employee record. Codes can be used once.

## 6. DATABASE SCHEMA

All tables: integer PK `id`; `created_at` where useful; FKs enforced
(`PRAGMA foreign_keys=ON` on connect).

**users** (`User`): username UNIQUE, email UNIQUE, password_hash, role CHECK IN
('employee','hr','admin'), full_name, is_active, created_at, last_login.

**departments** (`Department`): name UNIQUE, description, created_at.

**employees** (`Employee`) — live organization employees:
employee_code UNIQUE, user_id FK→users UNIQUE NULLABLE (association "has account" 0..1),
full_name, department_id FK→departments, job_role, job_level CHECK 1–5, date_joined,
employment_status CHECK IN ('active','left'), exit_date NULLABLE, created_at, updated_at.

**wellbeing_surveys** (`WellBeingSurvey`): employee_id FK, survey_period (e.g. '2026-Q4'),
environment_satisfaction, job_satisfaction, relationship_satisfaction, work_life_balance,
job_involvement (each INTEGER CHECK 1–4), overtime BOOLEAN, submitted_at.
UNIQUE(employee_id, survey_period).

**employee_feedback** (`EmployeeFeedback`): employee_id FK, category, message, submitted_at,
status CHECK IN ('new','reviewed'). Not used in statistics.

**performance_reviews** (`PerformanceReview`): employee_id FK, review_period, rating CHECK 1–4,
comments, reviewed_by FK→users, created_at. UNIQUE(employee_id, review_period).

**employee_datasets** (`EmployeeDataset`): name, original_filename, stored_path,
uploaded_by FK, uploaded_at, status CHECK IN ('uploaded','validated','cleaned','archived'),
is_active, raw_row_count, clean_row_count, validation_report JSON, cleaning_log JSON.
Only one dataset may be active.

**employee_records** (`EmployeeRecord`) — one row per cleaned IBM row:
dataset_id FK ON DELETE CASCADE, employee_number, age, attrition BOOLEAN, business_travel,
department_name TEXT (deliberately NOT an FK — IBM departments are not live departments),
distance_from_home, education, education_field, environment_satisfaction, gender,
job_involvement, job_level, job_role, job_satisfaction, marital_status, monthly_income,
num_companies_worked, overtime BOOLEAN, percent_salary_hike, performance_rating,
relationship_satisfaction, stock_option_level, total_working_years, training_times_last_year,
work_life_balance, years_at_company, years_in_current_role, years_since_last_promotion,
years_with_curr_manager. CHECK constraints on 1–4 scales. UNIQUE(dataset_id, employee_number).

**analysis_results** (`AnalysisResult`): analysis_type CHECK IN
('wellbeing','performance','attrition','correlation','department','question'), data_source CHECK IN
('historical','survey'), dataset_id FK NULLABLE, parameters JSON (filters, alpha, correction),
results JSON, insights JSON, sample_size, fingerprint (SHA-256, Phase 11), created_by FK, created_at.

**reports** (`Report`): report_type CHECK IN ('hr_analysis','employee_personal'),
analysis_result_id FK NULLABLE, employee_id FK NULLABLE, file_path, generated_by FK, created_at.

**system_settings** (`SystemSetting`): key PK, value, updated_at, updated_by FK.
Defaults: `alpha`=0.05, `correction_method`=`benjamini_hochberg` (or `bonferroni`),
`min_sample_size`=30, `min_group_size`=5, `survey_open`=true, `current_survey_period`,
`organization_name`.

**backup_records** (`BackupRecord`): file_path, created_by FK, created_at, note.

## 7. DATASET IMPORT, VALIDATION, CLEANING

Workflow (sequence diagram 3, corrected):
upload → validate → show validation summary → (fatal errors? reject, ask for re-upload) →
HR selects cleaning options → clean → show cleaning log → HR confirms → store → optionally set active.

**Upload**: save raw file unchanged to `uploads/<timestamp>_<name>.csv`; create
`employee_datasets` row with status `uploaded`.

**Required columns**: every column stored in `employee_records` (IBM names, e.g. `JobSatisfaction`).
Columns `EmployeeCount`, `Over18`, `StandardHours`, `DailyRate`, `HourlyRate`, `MonthlyRate`
are recognized but not stored; this is logged with the reason
(constant in every row / not meaningful for this analysis).

**Validation (read-only)** produces a JSON report; each check has status pass/warning/fail
plus affected CSV row numbers (1-based data rows, header excluded — document the convention):
- FATAL: file not parseable as CSV; zero data rows; any required column missing.
- Types: numeric columns parse as numbers; `Attrition`/`OverTime` ∈ {Yes, No};
  `BusinessTravel`, `Gender`, `MaritalStatus`, `Department` against allowed values.
- Ranges: EnvironmentSatisfaction, JobSatisfaction, RelationshipSatisfaction, WorkLifeBalance,
  JobInvolvement, PerformanceRating ∈ 1–4; Education 1–5; JobLevel 1–5; StockOptionLevel 0–3;
  Age 18–70; year/count columns ≥ 0; MonthlyIncome > 0.
- Missing values per column.
- Exact duplicate rows; duplicate EmployeeNumber.
- Logical consistency: YearsInCurrentRole ≤ YearsAtCompany ≤ TotalWorkingYears (warning only, never auto-removed).
- Constant columns.

**Cleaning options** (checkboxes, all logged with row numbers and before/after counts):
remove exact duplicate rows; remove rows with duplicate EmployeeNumber (keep first);
normalize text (trim whitespace, case-normalize Yes/No and categories);
remove rows with invalid/out-of-range values in required columns;
remove rows with missing values in required columns.
**No imputation.** Never fill in missing values.

**Store**: write cleaned rows to `employee_records` in one transaction; status `cleaned`.

## 8. VARIABLE REGISTRY (`analysis/variables.py`)

Each variable: `name`, `label`, `level` (binary / nominal / ordinal / continuous),
`valid_range` or `categories`, `role`, `scale_labels` (for 1–4 items).

| Role | Variables |
|---|---|
| Well-being predictors | EnvironmentSatisfaction, JobSatisfaction, RelationshipSatisfaction, WorkLifeBalance, JobInvolvement (ordinal 1–4); OverTime (binary) |
| Outcome: performance | PerformanceRating (ordinal; in IBM data effectively only 3 and 4) |
| Outcome: attrition | Attrition (binary) |
| Context / confounders | YearsAtCompany, DistanceFromHome, TrainingTimesLastYear, Age, MonthlyIncome, TotalWorkingYears (continuous); JobLevel (ordinal); Department, Gender, MaritalStatus, BusinessTravel (nominal) |
| Validation only | PercentSalaryHike (vs PerformanceRating; never treated as a predictor of performance) |

Scale labels: satisfaction & involvement 1=Low, 2=Medium, 3=High, 4=Very High;
WorkLifeBalance 1=Bad, 2=Good, 3=Better, 4=Best.

The live survey asks exactly the five 1–4 items plus overtime yes/no, with the same scale
labels (questions defined in code, not editable, to preserve comparability).

## 9. STATISTICS

### 9.1 Descriptive
Mean, median, SD, min, max, n, missing count for numeric/ordinal; frequency + percentage for
categorical and ordinal.

### 9.2 Well-Being Index (WBI)
WBI = mean of the five 1–4 items (EnvironmentSatisfaction, JobSatisfaction,
RelationshipSatisfaction, WorkLifeBalance, JobInvolvement). Range 1–4. Requires all five.
OverTime is excluded (shown separately). Computed for both sources.
Always compute and display **Cronbach's alpha** for the five items. If alpha < 0.7, display a
note that the items are not internally consistent, so WBI is a descriptive summary only and
inferential tests are reported per individual factor. (All hypothesis tests use individual
factors regardless.)

### 9.3 Test selection (`StatisticalAnalysis.select_test`) — chosen from registry levels
| X × Y | Test | Effect size |
|---|---|---|
| ordinal × ordinal, ordinal × continuous | Spearman ρ | ρ |
| continuous × continuous | Pearson r only when both continuous; otherwise Spearman | r / ρ |
| ordinal or continuous × binary (e.g. JobSatisfaction × Attrition) | Mann-Whitney U (two-sided) | rank-biserial r |
| binary × binary (OverTime × Attrition) | Chi-square (Yates for 2×2); Fisher exact if any expected count < 5 | φ |
| nominal × binary/nominal (Department × Attrition) | Chi-square; warn if >20% expected counts < 5 | Cramér's V |

- For continuous × binary also show Welch t-test as a secondary reference (clearly labeled).
- **Attrition × ordinal well-being items** (EnvironmentSatisfaction, JobSatisfaction,
  RelationshipSatisfaction, WorkLifeBalance, JobInvolvement): run BOTH Mann-Whitney U (rank-biserial r)
  AND a chi-square test of independence on the factor-level × Attrition table (4×2, Cramér's V, with
  the >20%-expected-counts-below-5 check). Both are in the same correction family and both are always
  reported — never choose between them based on the results. Reason shown in the UI: "Mann-Whitney
  tests for an ordered trend; chi-square tests whether attrition rates differ across levels at all,
  which also detects non-monotonic patterns." Rankings use the Mann-Whitney test (one entry per factor).
- **PerformanceRating**: count distinct values. If exactly 2 (as in the IBM data), treat it as
  two groups: compare each predictor between rating groups with Mann-Whitney U (in the correction
  family). Spearman ρ is shown only as a supplementary statistic OUTSIDE the correction family
  (labelled as such), because with a binary outcome it carries the same information. Display a note
  explaining the limited variance of the outcome.
- Every result displays the test name and a one-sentence reason for choosing it.
- Correlation matrix (heatmap) uses Spearman by default.

### 9.4 Significance and correction
- `alpha` and `correction_method` come from system settings.
- Within one analysis run, all p-values form one family; apply Benjamini–Hochberg (default)
  or Bonferroni. Show raw p and adjusted p. Significance is decided on adjusted p.

### 9.5 Effect size labels (absolute value)
< 0.1 negligible; 0.1–<0.3 small; 0.3–<0.5 medium; ≥ 0.5 large (ρ, r, rank-biserial r, φ, Cramér's V).

### 9.6 Sample-size rules and privacy
- If n < `min_sample_size`: show descriptives only, with the message
  "Inferential tests not performed: sample size (n = X) is below the configured minimum of Y."
- Mann-Whitney / chi-square require each group ≥ `min_group_size`, else "insufficient data".
- Live survey aggregates for any group smaller than `min_group_size` are hidden
  ("insufficient responses") to protect anonymity.

### 9.7 Insights (`analysis/insights.py`)
Templates filled from computed values only. Examples:
- Significant: "{X} showed a {strength} {direction} association with {Y}
  ({test}: {stat_name} = {value}, adjusted p = {p}, n = {n})."
- Not significant: "No statistically significant association was found between {X} and {Y}
  ({test}, adjusted p = {p}, n = {n})."
- Group rates: "Employees with {X} = {level} had an observed attrition rate of {rate}% (n = {n})."
- Significant but negligible effect: "{X} showed a statistically significant but negligible
  association with {Y} (…)" — the word "negligible" appears once. Significant results always state
  the effect size.
- Significant Mann-Whitney results on Attrition state the direction in plain language with the effect
  size, e.g. "Employees who left reported lower Job Satisfaction than those who stayed (Mann-Whitney U,
  rank-biserial r = −0.16, small, adjusted p < 0.001, n = 1470)."
- Attrition-rate sentences and tables cover ALL levels of each factor, not only the extremes.
Ranking question ("which factors relate most strongly…") = sort by absolute effect size,
showing significance alongside — separately for the six well-being factors (five items + OverTime)
and for the context variables, in both the insights and the result pages. Every insights panel ends with the note:
"These results describe associations in the selected data and do not establish causation."

## 10. ANALYSES (HR)

All analysis pages: choose data source (historical active dataset / live survey), optional
filters (department, gender, age band, job level, overtime), Run button, results saved to
`analysis_results`, "Generate report" button.

- **Well-being**: descriptives + distributions of the five items, overtime %, WBI + alpha.
- **Performance**: PerformanceRating distribution; each well-being factor + YearsAtCompany +
  TrainingTimesLastYear vs PerformanceRating (per 9.3); PercentSalaryHike validation check.
- **Attrition**: attrition count/rate; stayed vs left comparison for each well-being factor,
  OverTime, YearsAtCompany, DistanceFromHome; attrition rate per level of each factor; charts.
- **Correlation**: Spearman matrix of the well-being items, PerformanceRating, and numeric
  context variables, with p-values; Plotly heatmap. Attrition is NOT placed in the matrix
  (binary — handled in attrition analysis).
- **Department comparison**: per department — n, mean of each well-being item, mean WBI,
  mean performance rating, attrition rate, overtime %; chi-square for Department × Attrition.
- **Stratified analysis (Phase 9, optional)**: repeat a chosen attrition test within each JobLevel.

## 11. DASHBOARDS

**HR dashboard** (active dataset, with source switch): KPI cards — total employees, attrition
count, attrition rate, mean job satisfaction, environment satisfaction, work-life balance,
job involvement, performance rating; charts — attrition distribution, satisfaction
distribution, attrition rate by department. Keep it uncluttered. Show the data source and n.
Empty state when no dataset is active ("Import a dataset to begin").

**Employee dashboard**: profile, survey status for current period, latest well-being item
scores + WBI, history over periods, performance reviews, link to personal report.
Organization averages may be shown only for groups ≥ `min_group_size`.

## 12. REPORTS (ReportLab + Matplotlib)

**HR analysis report** (from a saved `AnalysisResult`): title page (organization, date,
generated by), methodology block (data source, dataset name, n, filters, cleaning summary,
tests used, alpha, correction method), descriptive tables, test results table (test, statistic,
raw p, adjusted p, effect size, label), charts, insights, limitations note (synthetic IBM data
where applicable; association not causation; limited PerformanceRating variance if detected).

**Employee personal report**: their profile, survey history, WBI, performance reviews.

Each generated PDF is recorded in `reports`.

## 13. ADMIN

Manage users (create, edit role, activate/deactivate, reset password), manage departments
(cannot delete a department with employees), settings (Section 6 defaults, validated),
backup (SQLite online backup API `sqlite3.Connection.backup` → `backups/`), restore (validate
file is SQLite with the expected tables; take an automatic safety backup first; then replace),
repository (list datasets with status/row counts, archive or delete datasets, table row
counts, `PRAGMA integrity_check`).

## 14. TESTING

pytest with an app fixture using `TestConfig` (in-memory DB, CSRF off).
Fixtures in `tests/data/`: `valid_sample.csv` (~40 rows with hand-checkable values),
`missing_values.csv`, `duplicates.csv`, `invalid_values.csv`, `missing_columns.csv`.

Required tests: login success; invalid login; inactive user blocked; role authorization
(employee→HR page = 403, HR→admin page = 403, etc.); registration with valid/used/invalid code;
password stored hashed; dataset upload; each validation check; cleaning options + log;
no imputation; descriptive stats against hand-computed values; Spearman and Mann-Whitney
against direct SciPy calls; chi-square + Cramér's V; Benjamini–Hochberg against a known example;
attrition rate; Cronbach's alpha against a known example; test selection per variable pair;
min sample size behavior; insights never contain forbidden causal words; non-significant
result still produces an insight; dashboard KPI calculations; HR and employee PDF generation;
employee cannot access another employee's report; backup/restore round trip.

## 15. PHASES (stop after each; summarize; suggest commit)

1. **Foundation** — app factory, config, extensions, all models (Section 6), auth
   (login/logout/register with code), `role_required`, base layout with role-specific sidebar,
   placeholder dashboards per role (no fake numbers), 403/404 pages, `seed.py`, README setup,
   tests for auth + RBAC. *Done when*: each demo account lands on its own dashboard and
   cross-role URLs return 403.
2. **Admin module** — Section 13 + tests.
3. **Dataset management** — Section 7 + tests + fixtures. *Done when*: IBM CSV imports, all
   bad fixtures show correct problems, cleaning log displayed.
4. **Analysis engine** — `analysis/` package + tests + `scripts/run_analysis.py` that runs every
   analysis on the active dataset, prints results, and writes CSV tables to `research_outputs/`.
   STOP and show the user the real findings before building pages.
5. **HR analysis pages** — Section 10 pages, filters, Plotly charts, saving results.
6. **HR dashboard + employee management** — Section 11 HR part, employee CRUD,
   performance review entry, feedback inbox.
7. **Employee module** — survey (with validation, one per period, closed when `survey_open`
   is false), feedback, employee dashboard, performance summary.
8. **Reports** — Section 12 + tests.
9. **Hardening** — full test pass, edge cases (no dataset, no surveys, empty filters),
   README with demo walkthrough, optional stratified analysis, final `docs/traceability.md`.
10. **REST API for external frontends** — JSON endpoints under `/api/v1/` for auth
   (itsdangerous signed token login in addition to session login), employees, surveys,
   datasets (upload/validate/clean/store), all analyses (with data source and filters),
   dashboards (KPIs and chart data as plain JSON), and reports (generate + download PDF).
   Same role rules as HTML routes. CORS only for origins listed in config. Document every
   endpoint in `docs/api.md` with request/response examples. Tests for auth, role blocking,
   and at least one endpoint per module. The Bootstrap UI remains the primary UI.
11. **Distinctive features** — all built on the existing analysis engine, controllers returning
   plain data, components.html macros and the theme block. No AI/ML; association language only.
   - *Research Question Wizard* (HR): 10–12 predefined plain-English questions (well-being →
     attrition, well-being → performance, department differences, overtime). Each shows a
     step-by-step panel: variables and measurement levels, the test chosen and why (select_test),
     the result (statistic, adjusted p, effect size + label, n), a plain-language answer and a
     "What this does not mean" line (no causation; limited-variance note for performance). Source +
     filters selectable; saved as `analysis_type = 'question'` (CHECK constraint extended through a
     migration-safe table rebuild).
   - *Benchmark Comparison* (HR): for a survey period, each of the five items and overtime compared
     between live survey data and the active IBM dataset — side-by-side distributions, Mann-Whitney U
     (chi-square for overtime) with effect size, BH across the six tests. Labelled as a comparison of
     two separate samples (never merged); min_sample_size / min_group_size respected.
   - *Well-being Hotspot Map* (HR): departments × six factors heatmap of % low ratings (1–2; % Yes for
     overtime), cells with n < min_group_size hidden, column links to the attrition result for the
     factor and the IBM attrition-rate contrast as a descriptive note. Labelled "descriptive — not a
     prediction".
   - *Reproducibility Certificate*: every AnalysisResult stores a SHA-256 fingerprint of its inputs
     (dataset id + row count + cleaning log, source, survey period, filters, alpha, correction method,
     analysis type, code version from `git describe`), shown short on result pages and in PDFs; a
     "Reproduce" button re-runs with the stored parameters and reports "Reproduced exactly" or the
     differing values.
   - *Methodology & Help* (all logged-in users; HR sees the full version): dataset description, how
     sources are kept separate, each test in simple language, glossary; "?" links next to statistics.
   New API endpoints in /api/v1 and docs/api.md; tests for every feature.

## 16. DEMO ACCOUNTS (created by `seed.py`; change before any real use)

| Role | Username | Password |
|---|---|---|
| Admin | admin | Admin@123 |
| HR Manager | hr | Hr@12345 |
| Employee | employee | Emp@12345 (linked to employee code EMP-0001) |

Seeded live departments: Engineering, Sales, Operations, Human Resources.
`python seed.py --demo-data` additionally creates ~15 sample employees with surveys and
reviews for demonstrating the survey data source; the README must state this is
**demonstration data, not research data**.

## 17. CODE CONVENTIONS

- PEP 8, type hints on public functions, docstrings explaining *why* (student must explain it).
- No business logic in routes or templates. No SQL string building (use the ORM).
- Flash messages for every success/error. Friendly error pages.
- Consistent UI: Bootstrap 5, sidebar per role, cards, tables, alerts; every chart titled with
  data source and n.
- UI must be easy to redesign later: every page extends templates/base.html; reusable UI pieces
  (KPI card, data table, chart container, alert, form field, page header, empty state, stat
  badge) are Jinja macros in templates/partials/components.html and used everywhere; all colors,
  fonts, spacing, radius and shadows are CSS variables in one :root block at the top of
  static/css/app.css; no inline styles or hard-coded colors in templates or JS; chart
  colors/fonts come from one theme config in analysis/visualization.py; templates contain no
  business logic.
