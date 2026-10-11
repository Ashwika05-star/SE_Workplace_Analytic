# Morning report — Employee Performance and Workplace Analytics System

Date: 2026-10-08. Detailed per-phase notes are in [PROGRESS.md](PROGRESS.md); requirement → code mapping is in
[docs/traceability.md](docs/traceability.md); the API is documented in [docs/api.md](docs/api.md).

## 1. Status

**All ten phases are finished, committed and tagged. 358 tests, 358 passed** (also with RuntimeWarning and
DeprecationWarning treated as errors).

| Phase | Name | Tag | Tests after phase |
|---|---|---|---|
| 1 | Foundation | `phase-1` | 52 |
| 2 | Admin module | `phase-2` | 139 |
| — | Spec update (API-ready / redesign-ready rules, Phase 10 added, Phases 1–2 refactored) | commit `4041a4d` | 145 |
| 3 | Dataset management | `phase-3` | 173 |
| 4 | Analysis engine | `phase-4` | 229 |
| 5 | HR analysis pages | `phase-5` | 249 |
| 6 | HR dashboard + employee management | `phase-6` | 274 |
| 7 | Employee module | `phase-7` | 298 |
| 8 | Reports | `phase-8` | 312 |
| 9 | Hardening | `phase-9` | 334 |
| 10 | REST API for external frontends | `phase-10` | 358 |

```bash
git log --oneline
git tag
```

## 2. Start the app

```bash
cd ~/Downloads/SE_Workplace_Analytic
```
```bash
source .venv/bin/activate
```
```bash
python app.py
```

Open http://127.0.0.1:5001. A dev server from the overnight run may still be running on port 5001; if
`python app.py` says the port is in use, just open the URL (or stop it with `lsof -nP -iTCP:5001 -sTCP:LISTEN`
and `kill <PID>`).

Run the tests:
```bash
python -m pytest -q
```

Research export (CSV tables + Markdown summary of every test):
```bash
python scripts/run_analysis.py --markdown research_outputs/results.md
```

The demo database already contains the IBM dataset (imported through the app and active), 10 saved analysis
results, 3 reports and the 15 demonstration employees. To start completely fresh: stop the server, move
`instance/app.db` somewhere else, then `python seed.py --demo-data` and re-import the IBM CSV (step H1 below).

Demo accounts: `admin` / `Admin@123`, `hr` / `Hr@12345`, `employee` / `Emp@12345`.

## 3. Click-by-click verification checklist

### Admin (log in as `admin`) — Phases 1, 2
- [ ] A1. You land on **Administrator dashboard**: cards for users (active/total), departments (4), datasets (1),
      last backup.
- [ ] A2. **Users → Create user**: create an HR account → log out → log in with it → HR dashboard. Back as admin:
      **Deactivate** it (login now refused), **Activate**, **Reset password**. Your own row has no Deactivate;
      changing your own role is refused.
- [ ] A3. **Departments**: create "Test" → **Delete** works; Delete is greyed out for departments with employees.
- [ ] A4. **Settings**: set alpha to `0.5` → error, nothing saved. Change the organisation name → navbar updates.
      Note: un-ticking **Survey open** closes the employee survey (check E3), then tick it again.
- [ ] A5. **Backup & restore**: Create backup → add a department → **Restore** that backup → department gone,
      safety backup listed, earlier backups still listed. Upload any non-database file → "not a SQLite database".
- [ ] A6. **Repository**: the IBM dataset (cleaned, active, 1470/1470 rows), table row counts,
      "PRAGMA integrity_check returned ok".
- [ ] A7. Open `/hr/dashboard` → **403**.

### HR Manager (log in as `hr`) — Phases 3–6, 8, 9
- [ ] H1. **Datasets**: the IBM dataset is listed. **Upload CSV** with `tests/data/invalid_values.csv` → validation
      summary shows failures with row numbers (2, 4, 6, 8, 9) and a warning for row 10; the six ignored columns
      with reasons. Tick *Normalize text* + *Remove rows with invalid…* → **Preview cleaning** → log shows rows
      9 normalised and 2, 4, 6, 8 removed → **Confirm and store 6 rows**. (Optional: admin → Repository →
      delete this test dataset afterwards.) `tests/data/missing_columns.csv` is rejected outright.
- [ ] H2. **Dashboard**: 8 KPI cards (1470 employees, 237 left, 16.1%, means ≈ 2.7, performance 3.15), 3 charts
      titled with source and n, department filter; **Live survey** switch shows the 15 demo responses with
      small departments hidden ("insufficient responses").
- [ ] H3. **Analysis → Attrition analysis → Set up and run** (historical, no filters) → result page: method block,
      charts, insights ending with the causation note, rates by level, stayed-vs-left table, tests table with raw
      and adjusted p, effect sizes and the reason for each test.
- [ ] H4. Run **Attrition** again with **Stratify by Job Level = OverTime** → stratified table per job level.
- [ ] H5. Run **Well-being**, **Performance** (note about only two rating values), **Correlation** (heatmap +
      matrix with * for significant), **Department comparison**. Try the **Live survey** source (n = 15 → "below the
      configured minimum", descriptives only).
- [ ] H6. On any result page **Generate report (PDF)** → **Reports** → **Download PDF**: title page, methodology,
      descriptive tables, test table, charts, insights, limitations.
- [ ] H7. **Employees → Add employee** → note the new code (EMP-0017). Open an employee → add a **performance
      review** (period `2026-Q3`); adding the same period twice is refused. Edit → status *Left* requires an exit date.
- [ ] H8. **Feedback inbox** → after E4, the message appears; **Mark reviewed**.
- [ ] H9. Open `/admin/users` or `/employee/survey` → **403**.

### Employee (log in as `employee`) — Phases 1, 7, 8
- [ ] E1. **Dashboard**: profile (EMP-0001), survey card "open", **Download my personal report (PDF)**.
- [ ] E2. **Well-being survey**: answer all six questions → "Thank you … your Well-Being Index: x.xx". Dashboard now
      shows your scores, WBI, organisation means (16 respondents ≥ 5) and the history chart. Answering again is refused.
- [ ] E3. (With A4 survey closed) the survey page says "The survey is currently closed."
- [ ] E4. **Feedback to HR**: send a message; it appears in your list with status *New*.
- [ ] E5. **My performance**: reviews added by HR in H7 (if you reviewed EMP-0001).
- [ ] E6. Open `/hr/dashboard` → **403**.

### New employee registration — Phase 1
- [ ] R1. Log out → **Register with your employee code** → use the code from H7 (or EMP-0002 … EMP-0016) →
      log in with the new account → employee dashboard. Using the same code again is refused.

### REST API — Phase 10
```bash
curl -s -X POST http://127.0.0.1:5001/api/v1/auth/token -H 'Content-Type: application/json' -d '{"username":"hr","password":"Hr@12345"}'
```
- [ ] P1. Copy the `token`, then `curl -H "Authorization: Bearer <token>" http://127.0.0.1:5001/api/v1/dashboards/hr`
      → JSON KPIs identical to H2.
- [ ] P2. Same call without the header → `401`; with an employee token → `403`.

## 4. Deviations and decisions made overnight

Full lists are under each phase in PROGRESS.md. The main ones:

**Spec update / refactor**
- Every model has `to_dict()`; controllers take ids and return dicts/`ActionResult` (API-ready rule).
- UI rebuilt from macros in `templates/partials/components.html`; one `:root` theme block in `static/css/app.css`;
  `tests/test_conventions.py` enforces no inline styles/colours, base-template use, no HTML in controllers and no
  Flask/DB imports in `analysis/`.

**Phase 3 — datasets**
- Row numbers are 1-based data rows (header not counted), shown on every report.
- Rejected uploads are kept with status `uploaded` (audit trail); cleaning is a preview until confirmed and is
  re-applied to the untouched raw file at store time; storing is blocked while blocking problems remain.
- Normalisation fixes spelling only; no imputation option exists.

**Phase 4 — analysis engine**
- Extra subclass `CorrelationAnalysis` (the schema has a `correlation` analysis type).
- With two performance-rating values, both Mann-Whitney and Spearman p-values are in the one correction family;
  the PercentSalaryHike validation check is outside it.
- Survey source: Attrition = employee has left; PerformanceRating = latest review; YearsAtCompany from date joined;
  gender/age filters reported as "not applied".
- Signed effect sizes (positive = the "Yes/Left" group is higher).

**Phase 5 — analysis pages**
- Every chart has a table of the same numbers (accessibility relief for light palette colours).
- Saved results store their chart figures, so re-opening a result shows exactly what was computed.

**Phase 6 — dashboard and employees**
- HR never sees individual survey answers (only which periods were submitted).
- Employees with any history cannot be deleted — mark them "left" instead.
- Feedback-inbox methods live in `EmployeeController`.

**Phase 7 — employee module**
- No employee ids in employee URLs (everything reads the logged-in user).
- Employees who have left cannot answer the survey; organisation averages need ≥ `min_group_size` respondents.
- Fixed feedback categories.

**Phase 8 — reports**
- HR reports: HR only. Personal reports: only the employee they belong to (HR/admin get 403). Admin: no reports.
- PDF charts are redrawn with Matplotlib from the saved chart data with the same THEME colours.

**Phase 9 — hardening**
- Stratification offered for attrition only, as its own correction family.
- Welch's t is not computed when a group has no spread (would be unreliable).

**Phase 10 — API**
- Token endpoint exempt from the session CSRF check (found in testing); session-cookie requests that change data
  need `X-CSRFToken`; bearer tokens do not.
- Rejected dataset upload returns 422; admin functions are web-only; tokens are stateless (expire after 8 h, stop
  working when the account is deactivated).

**Process**
- The run hit the usage limit during Phase 7; it was committed as `WIP Phase 7` and finished
  in the next session (tests, smoke test, docs), then tagged `phase-7` (the WIP commit was later combined into
  the single Phase 7 commit).

## 5. Needs your attention

1. **Commit author** — every commit is signed `Ashwika05-star <ashwikasinha27@gmail.com>` (your global git config),
   not your own email. Tell me if that should change; nothing has been pushed, so history can still be rewritten.
2. **Research findings to review** (`research_outputs/phase4_results.md`, git-ignored, local only):
   - Attrition 16.1%. **Cronbach's alpha of the five well-being items ≈ 0.002** — the items are essentially
     unrelated in this synthetic dataset, so the WBI is reported as descriptive only. Worth discussing in the paper.
   - Attrition is significantly (small effects) associated with Years at Company, OverTime, Job Involvement, Job
     Satisfaction, Environment Satisfaction and Distance from Home; not with Work-Life Balance (adj p = 0.053) or
     Relationship Satisfaction.
   - **No factor is associated with Performance Rating** (only values 3 and 4).
   - Stratified: OverTime × Attrition is strongest at Job Level 1 (φ = 0.38), small at level 2, not significant at
     levels 3–5.
3. **Demo database contents** — the IBM dataset is imported and active; 10 analysis results, 3 reports and 4 backup
   files (one backup file from the Phase 2 restore-bug check has no list entry) remain from smoke tests. The demo
   employee has **not** answered the current-period survey, so you can do that live.
4. **Fixed overnight**: the test suite was writing PDFs into the real `generated_reports/` folder; tests now use a
   temporary folder and the 130 stray test PDFs were removed (only the 3 referenced by the database remain).
5. **Tag placement** — the small follow-up (the per-test insight column in the research export) was later
   combined into the single Phase 4 commit, so `phase-4` includes it.
6. **Production settings** — set `SECRET_KEY` (and, only if you build a separate frontend, `CORS_ORIGINS`) before
   any real use, and change the demo passwords.
7. **PDF check method** — this Mac has no PDF renderer (poppler), so PDFs were verified by extracting their text and
   by viewing the chart images; please open one HR report and one personal report yourself (H6, E1).
8. `static/vendor/plotly/plotly.min.js` (4.8 MB, copied from the installed plotly package) is committed so the demo
   works offline.
