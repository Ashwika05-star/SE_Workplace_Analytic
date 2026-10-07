# Project Progress

Phases are defined in CLAUDE.md Section 15. Each finished phase is committed locally and
tagged `phase-N`. At the start of a session, read this file and `git log` to find the next phase.

| Phase | Name | Status | Completed | Commit | Tests |
|---|---|---|---|---|---|
| 1 | Foundation | Done | 2026-10-08 | `e10ea50` | 52 passed |
| 2 | Admin module | Done | 2026-10-08 | `11a4f3d` | 139 passed |
| 3 | Dataset management | Not started | — | — | — |
| 4 | Analysis engine | Not started | — | — | — |
| 5 | HR analysis pages | Not started | — | — | — |
| 6 | HR dashboard + employee management | Not started | — | — | — |
| 7 | Employee module | Not started | — | — | — |
| 8 | Reports | Not started | — | — | — |
| 9 | Hardening | Not started | — | — | — |
| 10 | REST API for external frontends | Not started | — | — | — |

**Next phase: 3 — Dataset management.**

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
