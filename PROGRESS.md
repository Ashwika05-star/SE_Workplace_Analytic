# Project Progress

Phases are defined in CLAUDE.md Section 15. Each finished phase is committed locally and
tagged `phase-N`. At the start of a session, read this file and `git log` to find the next phase.

| Phase | Name | Status | Completed | Commit | Tests |
|---|---|---|---|---|---|
| 1 | Foundation | Done | 2026-10-08 | `e10ea50` | 52 passed |
| 2 | Admin module | Not started | — | — | — |
| 3 | Dataset management | Not started | — | — | — |
| 4 | Analysis engine | Not started | — | — | — |
| 5 | HR analysis pages | Not started | — | — | — |
| 6 | HR dashboard + employee management | Not started | — | — | — |
| 7 | Employee module | Not started | — | — | — |
| 8 | Reports | Not started | — | — | — |
| 9 | Hardening | Not started | — | — | — |

**Next phase: 2 — Admin module.**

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
