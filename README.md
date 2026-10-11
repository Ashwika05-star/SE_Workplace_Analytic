# Employee Performance and Workplace Analytics System

University Software Engineering project (Flask + SQLite). Research objective:
*to analyze how workplace well-being factors are associated with employee performance and attrition.*
The full specification is in [CLAUDE.md](CLAUDE.md); phase-by-phase status, decisions and deviations are in
[PROGRESS.md](PROGRESS.md); requirement-to-code mapping is in [docs/traceability.md](docs/traceability.md).

No AI or machine learning is used anywhere: only descriptive statistics and classical tests
(pandas, NumPy, SciPy). Every number on screen is computed from the database at request time, and all
generated text describes **associations, never causation**.

## Setup

Requires Python 3.10 or newer (developed and tested on Python 3.14.8).

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python seed.py               # demo accounts, departments, default settings
python seed.py --demo-data   # optional: 15 demonstration employees (see note below)
python app.py                # http://127.0.0.1:5001
```

Port 5001 is used because macOS reserves 5000 for AirPlay Receiver.
Set a real secret key outside development: `export SECRET_KEY='<long random string>'`.

Put the IBM HR Analytics CSV (`WA_Fn-UseC_-HR-Employee-Attrition.csv`) in `sample_data/` yourself;
data files are not committed to git.

### Tests and research export

```bash
python -m pytest -q
python scripts/run_analysis.py --markdown research_outputs/results.md
```

`run_analysis.py` runs every analysis on the active dataset, prints the results and writes CSV tables
(and an optional Markdown summary) to `research_outputs/` for the paper.

## Putting it online

To open the app from any device, it can be hosted on PythonAnywhere's free plan with a permanent
`https://<username>.pythonanywhere.com` link. Step-by-step guide: [docs/deployment.md](docs/deployment.md).
Hosting uses `wsgi.py` (debug off), and secrets come from environment variables.

## Demo accounts (change before any real use)

| Role | Username | Password |
|---|---|---|
| Admin | admin | Admin@123 |
| HR Manager | hr | Hr@12345 |
| Employee | employee | Emp@12345 (linked to employee code EMP-0001) |

## Demonstration data

`python seed.py --demo-data` creates 15 employees named "Demo Employee 02" … "Demo Employee 16"
(codes EMP-0002 … EMP-0016) with well-being surveys for two periods and one performance review each.
**This is demonstration data, not research data.** It exists only to show the live-survey data source.
These employees have no login accounts, so their codes can be used to try the registration page.

Research analyses use the IBM HR Analytics dataset (synthetic benchmark data, 1470 rows).

## Demo walkthrough

1. **Import the data (HR)** — log in as `hr`. *Datasets → Upload CSV*, choose the IBM file.
   The read-only validation summary shows 12 checks (all pass for the IBM file) and the six columns
   that are recognised but not stored, with reasons. Leave the cleaning options empty → *Preview cleaning*
   → *Confirm and store 1470 rows* → *Set as active dataset*.
   (Try `tests/data/invalid_values.csv` to see failures, row numbers and the cleaning log.)
2. **Dashboard (HR)** — *Dashboard* shows 8 KPI cards and 3 charts for the historical dataset; switch to
   *Live survey* to see the survey source (never combined with the IBM data); filter by department.
3. **Analyses (HR)** — *Analysis* → pick e.g. *Attrition analysis* → choose the source and optional filters
   (optionally *Stratify by Job Level* with OverTime) → *Run analysis*. The result page shows the method,
   charts titled with source and n, insights ending with the causation note, and a tests table with raw and
   adjusted p-values, effect sizes and the reason each test was chosen. Results are saved.
4. **Reports (HR)** — on a result page click *Generate report (PDF)*; download it from *Reports*.
5. **Employees (HR)** — *Employees → Add employee* gives a one-time code (e.g. EMP-0017). Open an employee to
   add a performance review. *Feedback inbox* shows employee feedback.
6. **Register (new employee)** — log out, *Register with your employee code*, use the code from step 5.
7. **Employee** — log in as `employee`: *Well-being survey* (one per period), *My performance*,
   *Feedback to HR*, and *Download my personal report (PDF)* on the dashboard. Organisation averages appear
   only when at least 5 colleagues have answered (privacy).
8. **Distinctive features (HR)** — *Research questions*: pick one of 12 plain-English questions and get a
   step-by-step answer (variables, test and why, result, plain-language answer, "what this does not mean").
   *Benchmark comparison*: live survey vs the IBM benchmark, item by item (two separate samples).
   *Well-being hotspots*: departments × six factors heatmap of low ratings (descriptive, not a prediction).
   Every result page shows a reproducibility *fingerprint* and a *Reproduce* button. *Methodology & help* (all roles)
   explains the data, the tests and a glossary; "?" icons next to statistics link to it.
9. **Admin** — log in as `admin`: *Users* (create HR/admin accounts, deactivate, reset passwords),
   *Departments*, *Settings* (α, correction method, minimum sizes, survey open/closed, survey period),
   *Backup & restore* (with automatic safety backup), *Repository* (datasets, table counts, integrity check).

## REST API

A JSON API for external frontends lives under `/api/v1/` (token login with `POST /api/v1/auth/token`,
or the browser session). Same role rules as the web UI. Cross-origin access is off unless you list origins:
`export CORS_ORIGINS=http://localhost:3000`. Every endpoint, with request/response examples, is documented in
[docs/api.md](docs/api.md).

```bash
curl -X POST http://127.0.0.1:5001/api/v1/auth/token -H 'Content-Type: application/json' -d '{"username":"hr","password":"Hr@12345"}'
```

## Project layout

See CLAUDE.md Section 3. Layers: `routes/` + `templates/` (boundary) → `controllers/` (control, returns plain
data) → `analysis/` (pure statistics, no Flask/DB) and `models/` (entity). `reports/` builds PDFs.
The UI is built from macros in `templates/partials/components.html` and themed from one `:root` block in
`static/css/app.css`; chart colours come from `THEME` in `analysis/visualization.py`.
