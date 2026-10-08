"""Tiny, migration-safe schema upgrades for existing SQLite databases.

The project deliberately has no migration framework (keep it simple). `db.create_all()` creates
missing tables but never changes existing ones, so an older `instance/app.db` (or an older backup
being restored) needs these upgrades:

* Phase 11 — `analysis_results`: CHECK constraint gains 'question'; new `fingerprint` column.

SQLite cannot alter a CHECK constraint, so the table is rebuilt with SQLite's documented
12-step procedure: foreign keys off → create the new table → copy rows → drop the old table →
rename the new one → check foreign keys → foreign keys on. Rows, ids and the references from
`reports` are preserved. Running it on an up-to-date database does nothing.
"""
from __future__ import annotations

from sqlalchemy.engine import Engine
from sqlalchemy.schema import CreateTable


def _table_sql(conn, name: str) -> str:
    row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone()
    return row[0] if row else ""


def analysis_results_needs_upgrade(conn) -> bool:
    sql = _table_sql(conn, "analysis_results")
    return bool(sql) and ("'question'" not in sql or "fingerprint" not in sql)


def upgrade_schema(engine: Engine) -> list:
    """Apply any pending upgrades; returns a list of what was done (empty if nothing).

    Uses the raw sqlite3 connection because `PRAGMA foreign_keys` can only be switched
    outside a transaction, and the rebuild must run inside one explicit transaction.
    """
    from models import AnalysisResult  # local import: models need the app's db object first

    if engine.dialect.name != "sqlite":
        return []
    done = []
    raw = engine.raw_connection()
    conn = raw.driver_connection
    try:
        if not analysis_results_needs_upgrade(conn):
            return done
        table = AnalysisResult.__table__
        new_sql = str(CreateTable(table).compile(dialect=engine.dialect)).replace(
            "CREATE TABLE analysis_results", "CREATE TABLE analysis_results_new", 1)
        old_columns = [r[1] for r in conn.execute("PRAGMA table_info(analysis_results)")]
        shared = ", ".join(c.name for c in table.columns if c.name in old_columns)
        conn.commit()  # end any implicit transaction so the PRAGMA takes effect
        conn.execute("PRAGMA foreign_keys=OFF")
        try:
            conn.execute("BEGIN")
            conn.execute(new_sql)
            conn.execute(f"INSERT INTO analysis_results_new ({shared}) SELECT {shared} FROM analysis_results")
            conn.execute("DROP TABLE analysis_results")
            conn.execute("ALTER TABLE analysis_results_new RENAME TO analysis_results")
            problems = conn.execute("PRAGMA foreign_key_check").fetchall()
            if problems:
                raise RuntimeError(f"Foreign key problems after upgrading analysis_results: {problems}")
            conn.execute("COMMIT")
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.execute("PRAGMA foreign_keys=ON")
        done.append("analysis_results: added 'question' analysis type and fingerprint column")
    finally:
        raw.close()
    return done
