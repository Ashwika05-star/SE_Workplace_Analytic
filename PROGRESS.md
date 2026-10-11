# Project Progress

Phases are defined in CLAUDE.md Section 15. Each finished phase is committed locally and
tagged `phase-N`. At the start of a session, read this file and `git log` to find the next phase.

| Phase | Name | Status | Completed | Tag | Tests |
|---|---|---|---|---|---|
| 1 | Foundation | Done | 2026-10-08 | `phase-1` | 52 passed |
| 2 | Admin module | Done | 2026-10-08 | `phase-2` | 139 passed |
| 3 | Dataset management | Done | 2026-10-08 | `phase-3` | 173 passed |
| 4 | Analysis engine | Done | 2026-10-08 | `phase-4` | 229 passed |
| 5 | HR analysis pages | Done | 2026-10-08 | `phase-5` | 249 passed |
| 6 | HR dashboard + employee management | Done | 2026-10-08 | `phase-6` | 274 passed |
| 7 | Employee module | Done | 2026-10-08 | `phase-7` | 298 passed |
| 8 | Reports | Done | 2026-10-08 | `phase-8` | 312 passed |
| 9 | Hardening | Done | 2026-10-08 | `phase-9` | 334 passed |
| 10 | REST API for external frontends | Done | 2026-10-08 | `phase-10` | 358 passed |
| 11 | Distinctive features | Done | 2026-10-09 | `phase-11` | 408 passed |

**All eleven phases are complete.** Each phase is one commit marked by its `phase-N` tag (history tidied on
2026-10-12: helper commits folded into their phase commit, commit messages without co-author lines). See MORNING_REPORT.md for the Phase 1–10 summary and the Phase 11 section below.

---

## Hosting (2026-10-12)

The student chose to put the app online so it can be opened from any device, a deliberate exception to
CLAUDE.md rule 7 ("no cloud"). Added `wsgi.py` (production entry point, debug off), the
`SESSION_COOKIE_SECURE=1` option for HTTPS, and `docs/deployment.md` (live at https://ashwika.pythonanywhere.com; PythonAnywhere free plan: private-repo
clone with a read-only token, virtualenv, seed, WSGI config with SECRET_KEY, static files, Force HTTPS, change
the demo passwords first). No application logic changed.

---

## UI/UX redesign (2026-10-10 → 2026-10-11, merged into `main` on 2026-10-12)

Presentation-only redesign, developed on the `ui-redesign` branch and merged into `main`. Final look: warm
coral/peach palette (light) and neutral charcoal (dark), framed shell with a light sidebar, dashboards with a
welcome banner, stat tiles, an overview card (SVG ring + bars) and an Activity column of real recent records;
tabbed analysis results with "Show more" for long findings; dataset import stepper; survey wizard; toasts and
confirmation modals. No controller, model, database, API or statistics changes; only the chart theme in
`analysis/visualization.py`, display helpers, and two dashboard routes passing existing list data to the
Activity column. 410 tests passed (2 new convention tests). Details, per-page changes and how to switch back:
`docs/ui_redesign.md`. Review summary for publishing: `docs/review_summary.md`.

---

## Phase 11 — Distinctive features (2026-10-09)

### What was built
1. **Research Question Wizard** (`/hr/questions`): 12 predefined plain-English questions in four themes
   (well-being → attrition, well-being → performance, department differences, overtime). `QuestionAnalysis`
   (an `Analysis` subclass, saved as `analysis_type = 'question'`) shows six steps: the question, variables with
   measurement level and role, the test chosen and why (`select_test`, or both Mann-Whitney and chi-square for
   attrition × well-being items as in 9.3), the result table, a plain-language answer and "What this does not
   mean" (association only; limited-variance note for performance; synthetic-data note for IBM). Source,
   period and filters selectable; results saved, reproducible and printable to PDF.
2. **Benchmark Comparison** (`/hr/benchmark`): for a survey period, the five items + overtime of the live survey
   vs the active IBM dataset — side-by-side distribution charts and table, Mann-Whitney U (chi-square/Fisher for
   overtime) with effect sizes, Benjamini–Hochberg across the six. Labelled as two separate samples, never merged;
   descriptive only below `min_sample_size`; survey hidden below `min_group_size`.
3. **Well-being Hotspot Map** (`/hr/hotspots`): departments × six factors heatmap of % low ratings (1–2; % Yes
   for overtime) from either source, cells with n < `min_group_size` hidden, each factor linked to the latest
   attrition result (anchor per factor) with the IBM attrition-rate contrast; labelled "Descriptive — not a
   prediction".
4. **Reproducibility Certificate**: every saved `AnalysisResult` stores a SHA-256 `fingerprint` of its inputs
   (dataset id, stored row count, SHA-256 of the cleaning log, source, survey period, filters, α, correction
   method, minimum sizes, stratify factor, question id, analysis type, `git describe` code version); short form
   on result pages, full form in PDFs. "Reproduce" re-runs with the stored parameters (stored dataset and stored
   statistical settings, not the current ones), compares every value, and reports "Reproduced exactly" or lists
   the differing inputs and values.
5. **Methodology & Help** (`/help`, all roles; HR sees the full version with settings in use and which test is used
   when): dataset description (counts from the database), data-source separation, privacy, glossary of 17 terms.
   "?" icons (`help_link` macro, glossary ids in `data_table` headers) next to raw p, adjusted p, effect size and the
   fingerprint on result pages.
- **Schema**: `analysis_results` CHECK gains `'question'` and a `fingerprint` column. `app_core/migrations.py`
  rebuilds the table with SQLite's documented procedure (foreign keys off → new table → copy → drop → rename →
  `foreign_key_check` → foreign keys on) at start-up and after a restore; no-op when up to date. The real database
  was upgraded on start-up: 12 results and 5 reports preserved, integrity check ok.
- **API**: `GET /questions`, `POST /questions/<id>`, `GET /benchmark`, `GET /hotspots`, `POST /analyses/<id>/reproduce`,
  `GET /methodology` (35 API routes in total), documented in docs/api.md.
- Tests: 46 new in `tests/test_phase11.py`; **408 total**, passing with RuntimeWarning/DeprecationWarning as errors.
- Smoke test on the real app (IBM data + demo survey data): question q03 answered and reproduced exactly; old
  result #3 (saved before the post-review corrections) correctly reported as not reproduced (550 values differ);
  benchmark (survey n = 15 → descriptive only); hotspots for both sources (24 hidden survey cells); help page for all
  three roles; pages checked in the browser.

### Deviations / decisions
- **Each research question is its own correction family** (1–2 tests), so adjusted p can differ from the full
  analysis (e.g. Work-Life Balance × Attrition trend test: adjusted p 0.046 in the question vs 0.055 in the 13-test
  attrition analysis). A note on every question result says so.
- **Question type is not on the normal analysis menu**: it runs through the wizard (`ALL_ANALYSES` = the five types +
  `question`); the API's `POST /analyses` still accepts only the five types, questions use `/questions/<id>`.
- **Fingerprint includes more than the minimum list**: also the minimum sample/group sizes, stratify factor and
  question id, because they change results too; the cleaning log is included as its SHA-256.
- **Reproduce does not save** a new result; it uses the stored dataset even if another dataset is now active, and the
  stored settings even if the admin changed them. Chart figures (presentation) are excluded from the comparison;
  every computed value and insight sentence is compared (relative tolerance 1e-9).
- **Results saved before Phase 11 have no fingerprint**; Reproduce still works from their stored parameters and says
  the fingerprint was not recorded.
- **Benchmark and hotspot views are not saved** as AnalysisResults (they are exploratory views computed on request).
- **Hotspot cells are hidden below `min_group_size` for both sources** (the spec applies the rule to every cell).
- **The comparison test in the benchmark places both samples in one temporary table** only to run the two-sample test;
  they are never analysed as one sample, and the page says so.
- Methodology page is open to employees and admins (basic version), as the spec says "all logged-in users".

---

## Post-review statistical corrections (2026-10-08)

Applied after reviewing `research_outputs/phase4_results.md`. CLAUDE.md Sections 9.3 and 9.7 were updated to match.
Tests: 362 passed (also with RuntimeWarning/DeprecationWarning as errors).

1. **Attrition × each ordinal well-being item: Mann-Whitney U AND chi-square, both in the one family.**
   *Why:* Mann-Whitney only detects an ordered trend (leavers scoring generally lower or higher). Attrition can
   differ between levels without a steady trend (e.g. only the lowest level stands out); the chi-square test of the
   4×2 level × Attrition table (Cramér's V, with the >20%-expected-below-5 warning) detects that. Both are always
   reported and corrected together, so neither can be picked after seeing the results. The UI shows the reason
   "Mann-Whitney tests for an ordered trend; chi-square tests whether attrition rates differ across levels at all,
   which also detects non-monotonic patterns." Rankings use the Mann-Whitney test, so each factor appears once.
   (`AttritionAnalysis.analyze_relationships`, new `reason` argument in `StatisticalAnalysis.test_significance`,
   each test now carries `purpose`: primary / ordered_trend / any_level_difference / supplementary.)
2. **Observed attrition rate for every level** of every factor in the insights (tables and PDFs already listed all
   levels). *Why:* showing only the lowest and highest level hid middle levels and non-monotonic patterns.
3. **Plain-language direction for significant Mann-Whitney results**, with the effect size, e.g. "Employees who left
   reported lower Job Satisfaction than those who stayed (Mann-Whitney U, rank-biserial r = −0.16, small, adjusted
   p < 0.001, n = 1470)." Survey items use "reported", context variables "had". Performance uses "Employees rated 4
   … than those rated 3". *Why:* "a small negative association" did not say which group was higher. All significant
   sentences now include the effect size. The forbidden-words check still runs on every sentence.
4. **Significant but negligible wording**: "X showed a statistically significant but negligible association with Y
   (…)" — "negligible" appears once (previously "a negligible association …, although the effect size is negligible").
5. **Rankings split into two groups** — the six well-being factors (five items + OverTime) and the context variables
   (Years at Company, Distance from Home, Training Times Last Year …) — in the insights, the result pages (two
   ranking tables), the HR PDF and the research export (`*_rankings.csv`). *Why:* the research question is about
   well-being factors; mixing in context variables such as tenure (the strongest overall) hid the well-being order.
   A note explains that the rankings compare effect sizes from different tests.
6. **Performance with exactly two rating values**: Mann-Whitney U stays in the correction family; Spearman ρ is a
   supplementary statistic **outside** the family, labelled as such (insight, result-page table, PDF table,
   `performance_supplementary_spearman.csv`). *Why:* with a binary outcome Spearman carries the same information as
   Mann-Whitney, so counting both double-counted every factor in the correction.

### Which results changed (IBM data, BH correction, α = 0.05)
- **New finding — Work-Life Balance:** the new chi-square test is significant (χ² p = 0.001, adjusted p = 0.001,
  Cramér's V = 0.11, small) while its Mann-Whitney stays not significant (adjusted p = 0.055). Attrition is 31.2% at
  level 1 (Bad) versus 14–18% at levels 2–4: a non-monotonic pattern the trend test cannot see.
- **Chi-square also significant** for Environment Satisfaction (V = 0.12), Job Satisfaction (V = 0.11) and Job
  Involvement (V = 0.14); **not significant** for Relationship Satisfaction (V = 0.06, adjusted p = 0.155).
- **Attrition family grew from 8 to 13 tests**, so adjusted p-values rose slightly; no significance decision changed
  for the original 8 tests (e.g. Work-Life Balance Mann-Whitney 0.053 → 0.055, Relationship Satisfaction 0.102 → 0.111).
- **Performance family shrank from 15 to 8 tests** (Spearman removed); adjusted p-values changed slightly
  (e.g. Environment Satisfaction 0.784 → 0.836); still nothing significant.
- **Rankings** — well-being factors vs Attrition: OverTime (φ = 0.25), Job Involvement (0.17), Job Satisfaction
  (0.16), Environment Satisfaction (0.15) significant; Work-Life Balance (0.07) and Relationship Satisfaction (0.06)
  not significant on the trend test. Context: Years at Company (0.30), Distance from Home (0.12).
- Unchanged: attrition rate 16.1%, Cronbach's alpha 0.002, every effect size of the original tests, the department
  and correlation analyses.

---

## Phase 10 — REST API for external frontends

### What was built
- `routes/api.py` — 29 JSON endpoints under `/api/v1/` for auth, employees (+ reviews, feedback inbox),
  surveys (+ feedback), datasets (upload → validate → clean → store → activate), analyses (type, source,
  filters, survey period, stratification), dashboards (HR KPIs + Plotly chart JSON; employee dashboard) and
  reports (generate + PDF download). All call the existing controllers.
- **Auth**: `AuthenticationController.issue_api_token` / `verify_api_token` — itsdangerous
  `URLSafeTimedSerializer` (salt `api-token-v1`), lifetime `API_TOKEN_MAX_AGE` (default 8 h); the browser
  session also works. Same role rules as the HTML routes (401 / 403 in JSON).
- **CSRF**: the API blueprint is exempt from the form CSRF check, but session-cookie requests that change data
  must send `X-CSRFToken`; bearer-token requests need not (another site cannot attach a bearer token).
- **CORS**: headers only for origins in `CORS_ORIGINS` (env var, comma-separated; empty by default).
- JSON error responses for any `/api/...` 403/404/405/413/500.
- `docs/api.md` with every endpoint and request/response examples captured from the running code.
- Tests: 24 new in `tests/test_api.py`; 358 total (full suite also passes with RuntimeWarning and
  DeprecationWarning as errors).
- Smoke test with curl against the running app on the IBM data (tokens for HR and employee, 13 endpoint checks,
  401 without auth, no CORS headers by default, an analysis run through the API).

### Deviations / decisions
- **Token endpoint is exempt from the session CSRF check** (found in testing: a logged-in browser could not
  obtain a token). It authenticates with username + password itself.
- **Upload rejected by validation returns 422** (the dataset row is still created, as in the web UI).
- **Admin functions are not in the API** (Phase 10 lists the modules; admin stays web-only).
- **Tokens are stateless** (no server-side revocation list); they expire, and stop working as soon as the
  account is deactivated.

---

## Phase 9 — Hardening

### What was built
- **Optional stratified analysis**: on the attrition page, "Stratify by Job Level" repeats the chosen
  factor × Attrition test within each job level (own correction family, insights per level, table on the
  result page and in the PDF). Real IBM finding: OverTime × Attrition is strongest at Job Level 1
  (φ = 0.38, medium), small at level 2 (φ = 0.17), not significant at levels 3–5.
- **Edge cases** covered by 22 tests in `tests/test_hardening.py`: no dataset, archived dataset, no survey
  responses (every analysis type, dashboard, employee dashboard, PDF from an empty result), empty filters,
  filters that match one row, filters unavailable for the source, invalid source value.
- **Welch's t is not computed when a group has no spread** (the t-test would be unreliable); the table
  shows the reason instead. The full suite now passes with RuntimeWarning and DeprecationWarning as errors.
- **README** rewritten with a step-by-step demo walkthrough for all three roles.
- **docs/traceability.md** completed with a Phase 9 section and a one-table summary of every use case.
- Smoke test on IBM data: stratified attrition run (5 job levels) and its PDF report.

### Deviations / decisions
- Stratification is offered for the attrition analysis only (as Section 10 describes); the factor field is
  optional and ignored for other analysis types.
- The stratified tests are a separate correction family from the main attrition tests.

---

## Phase 8 — Reports

### What was built
- `reports/pdf_builder.py` (styles, themed tables, key-value blocks, page-number footer),
  `reports/static_charts.py` (Matplotlib Agg: bar, grouped bar, heatmap — same data and THEME as the web
  charts), `reports/hr_report.py`, `reports/employee_report.py`.
- **HR analysis report** from any saved result: title page (organisation, analysis, source, date, generated
  by), methodology (source, dataset or period, n, filters, cleaning summary, tests used, α, correction,
  who/when), notes, descriptive tables per analysis type, test results table (test, statistic, raw p,
  adjusted p, effect size, label), charts titled with source and n, insights ending with the causation
  note, limitations (synthetic IBM data or small survey samples; association not causation; limited
  PerformanceRating variance when detected; low Cronbach's alpha when detected).
- **Employee personal report**: profile, latest WBI, survey history table, performance reviews.
- `ReportController`: `request_report`, `compile_results_and_insights`, `save_report_record`, plus
  `report_for_download` (access check) and `list_reports`. Every PDF is saved in `generated_reports/` and
  recorded in `reports`.
- UI: "Generate report (PDF)" on every analysis result page (now that reports exist), HR "Reports" page,
  employee "Download my personal report (PDF)" button and list of previous reports.
- Tests: 14 new in `tests/test_reports.py` (PDF text checked by decoding the content streams); 312 total.
- Smoke test on real data: HR report for the IBM attrition result (5 pages) and the demo employee's
  personal report generated over HTTP; chart images inspected.

### Deviations / decisions
- **Access rules**: HR analysis reports — HR only. Personal reports — only the employee they belong to
  (HR and admin get 403). Admin has no report access (Section 5: admin is not HR analytics).
- **Reports are generated from saved results**, so a report always matches the result page it came from.
- **PDF charts are redrawn with Matplotlib** from the saved chart data (not screenshots of Plotly), using the
  same THEME colours.

---

## Phase 7 — Employee module

### What was built
- **`SurveyController`**: `request_survey` (open / submitted / closed / unavailable), `get_survey_items`
  (five fixed 1–4 questions + overtime, same scale labels as the IBM data), `validate_responses`,
  `store_survey_response`, `calculate_wellbeing_score`, `submit_survey`, `submit_feedback`, `my_feedback`.
- **Survey page**: one response per employee per period (form check + database UNIQUE constraint),
  closed when the admin sets `survey_open` = false, only for employees with status "active".
- **Feedback page**: category + message (5–2000 characters), own feedback history with status.
- **Employee dashboard**: profile, survey status for the current period, latest item scores + WBI,
  organisation averages (only when at least `min_group_size` colleagues answered that period),
  WBI history chart and table, performance reviews.
- **My performance page**: latest rating, average rating, number of reviews, review list.
- Survey questions live in `analysis/variables.py` (`SURVEY_QUESTIONS`, `OVERTIME_QUESTION`).
- Tests: 24 new in `tests/test_employee_module.py`; 298 total.
- The work was first committed as WIP when the overnight run hit the usage limit; tests, smoke test and
  docs were completed in the next session. The WIP commit was later combined into the single Phase 7 commit.

### Deviations / decisions
- **No employee ids in employee URLs**: every employee route reads `current_user`, so one employee
  cannot request another employee's data at all.
- **Organisation averages use everyone who answered the latest period the employee answered**
  (including the employee), and are hidden below `min_group_size`.
- **Employees who have left cannot answer the survey** even if their account is still active.
- **Feedback categories** are a fixed list (Workload, Work environment, Management, Career development, Other).
- **Link to the personal report** is added in Phase 8 (no dummy button now).
- Smoke test was read-only on the real database, so the demo employee's survey for the current
  period is still unanswered and available for your own demo.

---

## Phase 6 — HR dashboard + employee management

### What was built
- **HR dashboard** with a source switch (historical / live survey) and a department filter:
  8 KPI cards (total employees, attrition count, attrition rate, mean job satisfaction, environment
  satisfaction, work-life balance, job involvement, performance rating), three charts (attrition
  distribution, satisfaction distribution, attrition rate by department) titled with source and n,
  and an attrition-by-department table. Empty state "Import a dataset to begin." with an upload link.
- `analysis/dashboard.py` (pure KPI/chart functions) + `DashboardController.load_dashboard` / `apply_filter`.
- **Employee management** (`EmployeeController`): list (filter active/left), add (generates the
  EMP-xxxx registration code), view details, edit (incl. marking as left with an exit date), delete.
- **Performance reviews**: add from the employee page (period YYYY-Qn, rating 1–4, one per period).
- **Feedback inbox**: list (all / new / reviewed), mark as reviewed.
- Tests: 25 new in `tests/test_dashboard_employees.py`; 274 total.

### Deviations / decisions
- **Survey privacy on the dashboard**: if fewer than `min_group_size` survey responses match, the whole
  dashboard shows "insufficient responses"; department rows below the minimum are hidden.
- **HR does not see individual survey answers** on the employee page — only which periods were
  submitted. Survey results are reported in aggregate only, so employees can answer honestly.
- **Delete is only for records created by mistake**: an employee with an account, surveys, reviews,
  feedback or reports cannot be deleted; HR marks them as "left" instead (keeps history and FKs valid).
- **Feedback inbox methods live in `EmployeeController`** (`list_feedback`, `mark_feedback_reviewed`);
  the diagram has no separate feedback controller. Employees submit feedback via `SurveyController` (Phase 7).
- The dashboard's department filter is a GET form (read-only, bookmarkable; no CSRF needed).

---

## Phase 5 — HR analysis pages

### What was built
- **Analysis menu** (`/hr/analysis`): the five analyses with descriptions, data-source status
  (active dataset, survey periods with responses) and the 10 most recent saved results.
- **Run page** per analysis: data source (historical / live survey, never combined), survey period,
  filters (department, gender, age band, job level, overtime). Choices for departments and periods
  are read from the data.
- **Result page**: method block (source, dataset or period, n, filters, α, correction, minimums,
  who/when), notes (min-sample message, low alpha, limited performance variance, hidden groups),
  Plotly charts each titled with source and n, the insights panel ending with the causation note,
  type-specific tables (descriptives, response distribution, rating groups, rates by level, stayed vs
  left, correlation matrix with significance stars, department profile) and the full tests table
  (test + reason, statistic, raw p, adjusted p, effect size + label, significant, n; Welch t shown as
  secondary; chi-square warnings shown).
- **Saved results history** (`/hr/analysis/results`).
- `static/vendor/plotly/plotly.min.js` (copied from the installed plotly package, v4.1.1) and
  `static/js/charts.js`; new `insights_panel` component; RadioField support in `form_field`.
- Tests: 20 new in `tests/test_analysis_pages.py`; 249 total.
- Smoke test on the real app with the IBM data: all five analyses run and saved; charts verified to
  draw in the browser (no console errors from the result pages).

### Deviations / decisions
- **"Generate report" button is not shown yet**: reports are Phase 8, and rule 2 forbids dummy buttons.
- **Every chart has a table of the same numbers** next to it (accessibility relief for the three light
  palette colours, and useful for the paper).
- **Legend above charts** and taller heatmaps, after checking the rendered charts.
- **Results keep their chart figures**: each saved result stores its Plotly figure JSON, so re-opening a
  result shows exactly what was computed at the time.
- The smoke-test runs on the IBM data remain in the demo database as saved results.

---

## Phase 4 — Analysis engine

### What was built
- `analysis/variables.py` — variable registry (name, label, level, role, IBM source name, valid range /
  categories, scale labels) for every Section 8 variable.
- `analysis/statistical_analysis.py` — `StatisticalAnalysis`: descriptives, Spearman correlation matrix,
  `select_test` (from measurement levels, with a one-sentence reason), Spearman / Pearson / Mann-Whitney
  (rank-biserial r, Welch t as secondary) / chi-square (Yates on 2×2, φ) / Fisher exact / Cramér's V
  (with the >20% expected-<5 warning), Benjamini–Hochberg and Bonferroni, effect-size labels,
  group-size and no-variation guards ("insufficient data"), Cronbach's alpha.
- `analysis/base.py` — abstract `Analysis` with the template method `run()`; min-sample-size rule.
- `WellBeingAnalysis`, `PerformanceAnalysis`, `AttritionAnalysis`, `CorrelationAnalysis`, `DepartmentComparison`.
- `analysis/insights.py` — rule-based templates, forbidden causal wording check, causation note last.
- `analysis/visualization.py` — `Visualization.generate_graph` (bar, grouped bar, heatmap) and the single
  chart THEME (palette validated for colour-vision deficiency; contrast relief = tables beside charts).
- `analysis/filters.py` — department, gender, age band, job level, overtime.
- `controllers/analysis_controller.py` — `start_analysis`, `prepare_analysis_data` (historical or survey,
  never combined), `save_analysis_result` (D4), settings from system settings.
- `scripts/run_analysis.py` — runs everything on the active dataset, prints, writes CSV tables to
  `research_outputs/`, optional Markdown summary (`--markdown`).
- Tests: `tests/test_statistics.py` (27) and `tests/test_analyses.py` (29); 229 total.
- The IBM CSV was imported into the app database through the Phase 3 workflow (as HR: upload →
  12/12 checks pass → no cleaning needed → 1470 rows stored → set active), then the script was run.

### Real findings (IBM data, BH correction, α = 0.05) — full tables in `research_outputs/phase4_results.md`
- Attrition rate 16.1% (237 / 1470). Cronbach's alpha of the five items = 0.002 → WBI is descriptive only.
- **Attrition:** significant small associations with Years at Company (r = −0.30), OverTime (φ = 0.25),
  Job Involvement (−0.17), Job Satisfaction (−0.16), Environment Satisfaction (−0.15), Distance from Home
  (+0.12); Work-Life Balance (adj p = 0.053) and Relationship Satisfaction (0.102) not significant.
- **Performance:** no factor significantly associated (all |effect| ≤ 0.05); rating has only values 3 and 4.
  Validation: PercentSalaryHike vs rating ρ = 0.63.
- **Department × Attrition:** χ² = 10.80, adj p = 0.005, Cramér's V = 0.086 (negligible).

### Deviations / decisions
- **Extra class `CorrelationAnalysis`** (the class diagram lists four subclasses; the schema's
  `analysis_type` includes `correlation`, so it gets its own subclass for the same template method).
- **Performance with two rating values:** both Mann-Whitney and Spearman p-values are in the one
  correction family (the spec says all p-values of a run form one family).
- **PercentSalaryHike validation check** is kept outside the correction family (it is a check of the
  data, not one of the research hypotheses).
- **Survey data source:** PerformanceRating = the employee's latest review; Attrition = employment
  status "left"; YearsAtCompany = whole years since joining; gender/age filters are not available and
  are reported as "not applied" rather than silently ignored.
- **Signed effect sizes:** rank-biserial r and φ are positive when the "Yes/Left" group is higher.
- **Fisher's exact test** reports χ² alongside, and its p-value is the one used.
- `research_outputs/` is git-ignored (as specified), so the CSV tables and `phase4_results.md` are local only.

---

## Phase 3 — Dataset management

### What was built
- **`utils/dataset_validation.py`** (pure pandas): column map IBM → `employee_records`, the six
  recognised-but-not-stored columns with logged reasons, every Section 7 check (parse, zero rows,
  required columns, numeric types, Yes/No, allowed categories, ranges, missing values, exact
  duplicates, duplicate EmployeeNumber, logical consistency, constant columns), and the five
  cleaning options applied in a fixed order with a per-step log (original row numbers, before/after).
- **`DatasetController`**: `upload_dataset`, `validate_dataset`, `clean_dataset(options)`,
  `store_dataset`, `set_active_dataset` (+ list/get). Returns dicts / `ActionResult`.
- **HR pages**: dataset list, upload, and a detail page that walks through the 4 steps
  (upload → validation summary → cleaning preview + log → confirm and store → set active).
- **Fixtures** in `tests/data/` generated by `tests/data/make_fixtures.py` (formula-based, hand-checkable):
  `valid_sample.csv` (40 rows), `missing_values.csv`, `duplicates.csv`, `invalid_values.csv`, `missing_columns.csv`.
- **Tests:** 28 new in `tests/test_datasets.py` (173 total), including the real IBM CSV
  (1470 rows, all 12 checks pass) when it is present in `sample_data/`.
- Smoke test on the running app: upload → clean → store over HTTP; the detail page checked in
  the browser; the smoke dataset then deleted through the admin repository.

### Deviations / decisions
- **Row-number convention:** 1-based data rows, header not counted (shown on every report).
- **Rejected uploads are kept** with status `uploaded` and their fatal report (an audit trail);
  the HR Manager uploads a corrected file. Admin can delete them from the repository.
- **Cleaning is a preview until confirmed.** The options are saved in `cleaning_log`, and at
  "store" the cleaning is re-applied to the untouched raw file, so no temporary cleaned file is needed.
- **Storing is blocked while blocking problems remain** (type, Yes/No, category, range, missing
  values, duplicate EmployeeNumber). Warnings (exact duplicates already covered by duplicate IDs,
  logical consistency, constant columns) do not block.
- **Normalisation only fixes spelling** (whitespace, capitalisation of known values); it never
  guesses a value. There is no imputation option.
- **Cleaning order** is fixed: normalise → exact duplicates → duplicate IDs → missing → invalid.
- **Text-only reading** (`dtype=str`, `utf-8-sig` to drop the IBM file's byte-order mark).
- **`ConfirmForm`** moved to `forms/common.py`; new `MultiCheckboxField` in `forms/fields.py`.

---

## Spec update (2026-10-08) — API-ready and redesign-ready rules, Phase 10 added

- CLAUDE.md Section 1: controllers and analysis classes return plain Python data (dicts/lists).
- CLAUDE.md Section 17: redesign-ready UI rules (components.html macros, one `:root` theme block,
  no inline styles/hard-coded colours, chart theme in `analysis/visualization.py`).
- CLAUDE.md Section 15: Phase 10 — REST API for external frontends.
- **Refactor of Phases 1–2 to comply:**
  - Every model has `to_dict()` (datetimes as ISO strings); `ActionResult.to_dict()`.
  - `AdminController` now takes ids and returns dicts; `AuthResult.user` and
    `DashboardController.employee_dashboard()` return dicts.
  - `templates/partials/components.html`: page_header, card, kpi_card, stat_badge, alert,
    empty_state, data_table, chart_container, definition_list, form_field(s), post_button.
    All existing pages rebuilt from these macros; `_field.html` removed.
  - `static/css/app.css`: one `:root` block holds every colour/font/spacing/radius/shadow;
    Bootstrap's variables and button colours are re-pointed at it.
  - Jinja filters `dt`, `num`, `pval` for display formatting.
  - `tests/test_conventions.py` (6 tests) enforces: no inline styles, no colours outside `:root`,
    every page extends base.html, controllers produce no HTML, `analysis/` has no Flask/DB imports.
- Tests: 145 passed.

---

## Phase 2 — Admin module

### What was built
- **`AdminController`** (`controllers/admin_controller.py`) with the Section 4 methods
  `manage_users`, `manage_departments`, `configure_system`, `backup_database`,
  `restore_database`, `repository_stats`, plus helpers for each action. A shared
  `ActionResult` (`controllers/result.py`) carries success + message back to the routes.
- **Users:** list, create HR/admin accounts, edit name/email/role, activate/deactivate,
  reset password. Safeguards: an admin cannot change their own role or deactivate themselves
  (so there is always at least one working admin); role *employee* is only for accounts linked
  to an employee record, and linked accounts stay employees.
- **Departments:** list with employee counts, create, edit, delete (refused while the
  department has employees; names unique ignoring case).
- **Settings:** all seven Section 6 settings with validation (alpha 0.001–0.10, correction
  method BH or Bonferroni, min sample size 10–10000, min group size 2–1000 and not above the
  min sample size, period `YYYY-Qn`, organization name 1–100 chars); saved all-or-nothing,
  `updated_by` recorded.
- **Backup:** SQLite online backup API (`sqlite3.Connection.backup`) to `backups/`, recorded in
  `backup_records`.
- **Restore** (from the backup list or an uploaded `.db/.sqlite/.sqlite3` file): validates the
  SQLite header, `PRAGMA integrity_check` and that every application table exists; takes an
  automatic safety backup; then copies the backup into the live database with the same API.
  Backup history is preserved across restores.
- **Repository:** dataset list (status, active, raw/clean rows), archive, delete (cascades
  records and removes the raw upload; refused if saved analyses use the dataset), row counts
  for every table, `PRAGMA integrity_check`.
- **Admin dashboard:** live counts (users active/total, departments, datasets, last backup).
- **UI:** admin sidebar links, confirmation prompts on destructive buttons (`static/js/app.js`),
  friendly 413 page for uploads over 10 MB.
- **Tests:** 87 new tests in `tests/test_admin.py` (139 total), including the full
  cross-role 403 matrix for every admin URL and a backup/restore round trip.

### Bugs found and fixed during verification
- Settings: WTForms `DataRequired` treats `0` as empty, so `alpha = 0` showed "This field is
  required" instead of the range error. Numeric settings now use `InputRequired`.
- Restore: restoring an older snapshot removed the list entries for later backups (and the
  restored one), because a backup's own record is written after its snapshot. The backup
  history is now carried over across a restore; covered by `test_backup_restore_round_trip`.

### Deviations from the spec
- **Admins create HR/admin accounts only.** Employee accounts come from registration with an
  HR-issued code (Section 5), so every employee account is linked to an employee record.
- **Datasets cannot be deleted while saved analyses reference them**; archive is offered instead.
- **Deleting a dataset also deletes its raw upload file** in `uploads/`.
- **Restore accepts a listed backup or an uploaded file**; uploaded files are kept in `backups/`.
- **Tests write backups/uploads to a temporary folder**, never the real `backups/`.

---

## Phase 1 — Foundation

### What was built
- **App skeleton:** application factory (`app_core/create_app`), `Config` / `TestConfig`,
  extensions (SQLAlchemy, Flask-Login, CSRFProtect), SQLite foreign keys switched on for every connection.
- **All 12 entity models (Section 6)** with CHECK, UNIQUE and FK constraints. The database
  itself enforces "only one active dataset" with a partial unique index.
- **Authentication (`AuthenticationController`):** login (`authenticate_user` → `validate_credentials`
  → `get_user_role` → `create_session`), logout (CSRF-protected POST), and registration with a
  single-use employee code (`register_with_code`). Inactive users are blocked, including mid-session.
- **Access control:** `@role_required` decorator, role-specific sidebar, 403/404/500 pages.
- **Dashboards:** one per role showing only real data (account details; the employee also sees
  their own profile). No placeholder numbers.
- **`seed.py`:** demo accounts, 4 departments, default settings; `--demo-data` adds 15 labeled
  demonstration employees with surveys and reviews. Safe to rerun.
- **Docs:** README setup instructions, `docs/traceability.md`.
- **Tests (52):** login/logout, invalid and inactive login, registration (valid / used /
  invalid / former-employee code, duplicates, password rules), password hashing, CSRF,
  full cross-role 403 matrix, database constraints, seed.

### Deviations from the spec
- **Port 5001** instead of Flask's default 5000: macOS AirPlay Receiver uses port 5000.
- **Password hash method fixed to PBKDF2-SHA256** (`werkzeug.security`), not Werkzeug's default
  scrypt. It was first needed because the macOS system Python 3.9 has no scrypt. Kept for
  consistency after moving to Python 3.14.8, where both methods were verified to work.
- **Python:** initially built on the macOS system Python 3.9.6, then the virtual environment was
  recreated on **Python 3.14.8** (meets the 3.10+ requirement) and all 52 tests re-run. The code
  remains 3.9-compatible.
- **`sample_data/*.csv` is git-ignored**: the IBM CSV must be placed in `sample_data/` manually.
- **Error pages** live in `templates/errors/` (Section 3 does not list a folder for them).
- **Login ignores the `?next=` parameter** and always goes to the role's dashboard, which avoids
  open-redirect risks.
- **`api` blueprint not created yet.** It is listed in Section 3 but nothing needs it in Phase 1.
