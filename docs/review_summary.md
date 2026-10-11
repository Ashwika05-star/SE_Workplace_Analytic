# Project review summary — Employee Performance and Workplace Analytics System

Prepared on 2026-10-11 for a final review before publishing the code to GitHub.
The full specification is `CLAUDE.md`; progress history is in `PROGRESS.md`.

**Research objective:** to analyse how workplace well-being factors are associated with employee
performance and attrition.

**Question for the reviewer:** is the project complete against `CLAUDE.md` (Sections 0–17,
Phases 1–11), and is it ready to push to a private GitHub repository?

---

## 1. Overall status

| Item | Status |
|---|---|
| Phases 1–11 (CLAUDE.md Section 15) | All done, each committed and tagged `phase-1` … `phase-11` on `main` |
| Post-review statistical corrections | Done (Sections 9.3 and 9.7 updated to match) |
| Test suite | **410 passed**, also with `-W error::RuntimeWarning -W error::DeprecationWarning` |
| UI/UX redesign | Done on branch `ui-redesign` (committed in small steps on top of `main`); **not merged yet** |
| Documentation | README (setup, demo walkthrough, API), `docs/traceability.md`, `docs/api.md`, `docs/ui_redesign.md`, `PROGRESS.md` |
| GitHub | **Not pushed yet** — no remote is configured. This review comes first. |

Environment: Python 3.14.8, Flask 3.x, SQLite, pandas / NumPy / SciPy, Plotly, Matplotlib, ReportLab,
Bootstrap 5. All front-end assets (Bootstrap, Plotly, Bootstrap Icons, Inter font) are served locally,
so the demo works offline.

## 2. Non-negotiable rules (CLAUDE.md Section 0)

| Rule | How it is met |
|---|---|
| 1. No AI/ML | Only pandas, NumPy and SciPy statistics. No scikit-learn, models, LLM calls or chatbots. |
| 2. Never hard-code results | Every number, chart and sentence is computed from the database at request time. The dashboard "Activity" lists show real records only. |
| 3. Association, never causation | Insight sentences are built from templates; a test checks every generated sentence for the forbidden causal words. |
| 4. Report non-significant results | Non-significant tests always produce an insight sentence (tested). |
| 5. Two data sources, never merged | Historical IBM dataset and live survey data are analysed separately; each result records its source. The benchmark comparison tests the two as separate samples and says so. |
| 6. Never silently modify data | Validation is read-only; cleaning only runs on the options HR selects, every change is logged and shown, and nothing is imputed. |
| 7. Keep it simple | Flask + SQLite monolith; no React/Node/Docker/cloud/Celery/Redis/SMTP; three roles only. |

## 3. What was built, by phase

| Phase | Content |
|---|---|
| 1 Foundation | App factory, config, all models (Section 6), login/logout/registration with one-time employee code, `@role_required`, 403/404 pages, `seed.py` |
| 2 Admin | Users (create, edit role, activate/deactivate, reset password), departments (cannot delete one with employees), validated settings, backup (SQLite online backup API), restore (validated, safety backup first), repository (dataset status/row counts, archive/delete, table counts, `PRAGMA integrity_check`) |
| 3 Dataset management | Upload → read-only validation (fatal errors, types, ranges, missing values, duplicates, logical consistency, constant columns, with 1-based row numbers) → HR-selected cleaning with a full log → store in one transaction → set active |
| 4 Analysis engine | `Analysis` template method with `WellBeingAnalysis`, `PerformanceAnalysis`, `AttritionAnalysis`, `DepartmentComparison`; `StatisticalAnalysis` (descriptives, correlation matrix, test selection, significance, correction, Cronbach's alpha); variable registry; rule-based insights; `scripts/run_analysis.py` exports CSV tables |
| 5 HR analysis pages | Source + filters, Plotly charts, results saved to `analysis_results`, report button |
| 6 HR dashboard + employees | KPI dashboard with source switch, employee CRUD with codes, performance reviews, feedback inbox |
| 7 Employee module | Survey (fixed questions, one per period, closed when `survey_open` is false), feedback, employee dashboard, performance summary |
| 8 Reports | HR analysis PDF and employee personal PDF (ReportLab + Matplotlib), recorded in `reports` |
| 9 Hardening | Edge cases (no dataset, no surveys, empty filters), optional stratified analysis by JobLevel, README walkthrough, final traceability |
| 10 REST API | `/api/v1/` with session or signed-token auth, same role rules, CORS for configured origins only, documented in `docs/api.md` |
| 11 Distinctive features | Research Question Wizard (12 questions), Benchmark Comparison, Well-being Hotspot Map, Reproducibility fingerprint + "Reproduce", Methodology & Help with glossary |

## 4. Statistics (Section 9) — key points

- Test selection from measurement levels: Spearman, Pearson (continuous × continuous only), Mann-Whitney U
  with rank-biserial r, chi-square with φ / Cramér's V (Fisher's exact test when expected counts are small),
  Welch t-test as a labelled secondary reference.
- Attrition × each ordinal well-being item: Mann-Whitney U **and** chi-square, both in one correction family.
- PerformanceRating has only two values in the IBM data, so the two rating groups are compared with Mann-Whitney U.
  Spearman is shown as a supplementary statistic outside the correction family, with a limited-variance note.
- Benjamini–Hochberg (default) or Bonferroni within each analysis run; significance decided on adjusted p;
  effect-size labels per Section 9.5.
- Sample-size rules: descriptives only below `min_sample_size`; groups below `min_group_size` are "insufficient
  data", and live-survey groups below it are hidden for privacy.
- Well-Being Index with Cronbach's alpha and the alpha < 0.7 note.

Main findings on the IBM data (α = 0.05, BH): OverTime (φ = 0.25), Job Involvement, Job Satisfaction and
Environment Satisfaction show small significant associations with attrition. Work-Life Balance shows a
non-monotonic pattern: attrition is 31.2% at level 1 versus 14–18% at levels 2–4, significant by
chi-square only. No well-being factor is significantly associated with PerformanceRating.

## 5. Testing (Section 14)

410 automated tests in `tests/` cover:
- **Auth and roles:** authentication, RBAC, registration codes, password hashing.
- **Data and statistics:** dataset upload, every validation check, cleaning options and the no-imputation rule; descriptive statistics against hand-computed values; Spearman and Mann-Whitney against SciPy; chi-square and Cramér's V; Benjamini–Hochberg and Cronbach's alpha against known examples; test selection and the minimum-sample-size rules.
- **Insight wording:** the forbidden-words check and non-significant insights.
- **Outputs and admin:** dashboard KPIs, HR and employee PDFs, the employee report access check, and the backup/restore round trip.
- **Later phases:** the REST API and every Phase 11 feature.
- **Code conventions** (`tests/test_conventions.py`): no inline styles or hard-coded colours in templates or JS, a single `:root` colour block, local assets only, controllers returning plain data, and no Flask or database imports in `analysis/`.

## 6. UI/UX redesign (branch `ui-redesign`, not merged)

Presentation only. No controller, model, database, API or statistics logic changed. Outside templates and
static files, the only changes are:
- the chart colour theme in `analysis/visualization.py`;
- small display helpers (`utils/navigation.py`, Jinja filters in `app_core/__init__.py`);
- two dashboard routes that pass recent analyses, feedback, backups and datasets to the Activity column, using existing controller list methods.

The redesign provides:
- **Look and theme:** a warm coral/peach palette (WCAG AA contrast checked), light and dark mode, and an Inter font with Bootstrap Icons.
- **Layout:** a collapsible sidebar; dashboards with a welcome banner, stat tiles, an overview card and an Activity column.
- **Analysis results:** tabbed pages (Summary / Charts / Statistical tests / Data tables) plus a "Method & reproducibility" panel.
- **Workflows:** a 4-step dataset import, a one-question-per-card survey, toasts and confirmation dialogs.
- **Phones and access:** responsive layout down to phone width, keyboard focus states, and reduced-motion support.

Nothing was removed; long content is folded behind "Show more", "Details" or "View data table" sections.
`main` keeps the original design, and `docs/ui_redesign.md` explains every change and how to switch back.

## 7. Documented deviations from the spec (all recorded in PROGRESS.md)

- Port 5001 instead of 5000 (macOS AirPlay uses 5000).
- Password hashing fixed to PBKDF2-SHA256 (`werkzeug.security`).
- `sample_data/*.csv` is git-ignored; the IBM CSV must be downloaded separately (README explains this).
- Login ignores `?next=` to avoid open redirects.
- Each research question is its own correction family, so its adjusted p can differ slightly from the full analysis (a note on the page says so).
- Benchmark and hotspot views are exploratory and not saved as analysis results.
- Results saved before Phase 11 have no fingerprint; "Reproduce" still works and says so.

## 8. Known limitations (stated in the app and reports)

- The IBM HR dataset is synthetic benchmark data, not records of a real organisation.
- PerformanceRating has only two values (3 and 4) in the IBM data, so performance results are limited.
- The live-survey demo data (`seed.py --demo-data`, 15 employees) is demonstration data, not research data.
- All results are associations, not causes.

## 9. Pre-publish checklist (GitHub)

| Check | Result |
|---|---|
| Database, uploads, backups, generated PDFs, research outputs, IBM CSV, virtual env, screenshots git-ignored | Yes (`.gitignore`) |
| No real secrets in tracked files | Yes. `SECRET_KEY` comes from an environment variable with a dev-only fallback; the test config uses a test key. |
| Demo passwords in README and `seed.py` | Present by design (CLAUDE.md Section 16); README says to change them before real use. |
| Repository size | About 6 MB (largest file: local `plotly.min.js`, 4.7 MB) |
| Tests pass on both branches | `main` at phase-11: 408 passed; `ui-redesign`: 410 passed |
| Recommended visibility | **Private** until the project has been graded |

## 10. Decisions still open for the student

1. Push to GitHub: private repository (recommended), with `main`, `ui-redesign` and the `phase-*` tags.
2. Whether to merge `ui-redesign` into `main` after review.
3. Hosting online is **not planned**: CLAUDE.md rule 7 says "no cloud", and it would expose the demo logins.
