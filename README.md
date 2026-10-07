# Employee Performance and Workplace Analytics System

University Software Engineering project (Flask + SQLite). Research objective:
*to analyze how workplace well-being factors are associated with employee performance and attrition.*
The full specification is in [CLAUDE.md](CLAUDE.md).

**Current status: Phase 1 — Foundation** (authentication, roles, database schema, dashboards shell).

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

Run the tests:

```bash
python -m pytest -q
```

Set a real secret key outside development: `export SECRET_KEY='<long random string>'`.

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

Research analyses use the IBM HR Analytics dataset (synthetic benchmark data, 1470 rows),
imported in a later phase. The CSV is not committed to git: place
`WA_Fn-UseC_-HR-Employee-Attrition.csv` in `sample_data/` yourself.

## Project layout

See CLAUDE.md Section 3. Layers: `routes/` + `templates/` (boundary) → `controllers/` (control)
→ `models/` (entity). Requirement-to-code mapping is in [docs/traceability.md](docs/traceability.md).
