"""A stale watermark must not leave the v23 user-group tables missing.

Databases restored from a fork with a different migration numbering can report
``_schema_version = 29`` while upstream's 023 never ran. Expert startup then
fails with ``no such table: resource_group_grant``. ``run_migrations`` must
repair the physical schema regardless of the watermark.
"""

from __future__ import annotations

from pathlib import Path

from octop.infra.db.migrate import run_migrations
from octop.infra.db.pool import SqlitePool

_USER_GROUP_TABLES = ("user_group", "user_group_member", "resource_group_grant")


def _table_names(db: SqlitePool) -> set[str]:
    with db.connect() as conn:
        rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    return {str(row["name"]) for row in rows}


def _columns(db: SqlitePool, table: str) -> set[str]:
    with db.connect() as conn:
        rows = conn.execute(f"PRAGMA table_info({table})").fetchall()
    return {str(row["name"]) for row in rows}


def test_run_migrations_recreates_user_group_tables_at_current_watermark(
    tmp_path: Path,
) -> None:
    pool = SqlitePool(tmp_path / "octop.db")
    run_migrations(pool)
    with pool.connect() as conn:
        watermark = int(conn.execute("SELECT version FROM _schema_version").fetchone()[0])
        for table in _USER_GROUP_TABLES:
            conn.execute(f"DROP TABLE {table}")
    assert not (set(_USER_GROUP_TABLES) & _table_names(pool))

    run_migrations(pool)

    assert set(_USER_GROUP_TABLES).issubset(_table_names(pool))
    with pool.connect() as conn:
        assert int(conn.execute("SELECT version FROM _schema_version").fetchone()[0]) == watermark
    assert {"enabled", "avatar_icon"}.issubset(_columns(pool, "user_group"))
    with pool.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM resource_group_grant").fetchone()[0] == 0


def test_run_migrations_user_group_tables_idempotent(tmp_path: Path) -> None:
    pool = SqlitePool(tmp_path / "octop.db")
    run_migrations(pool)
    run_migrations(pool)
    assert set(_USER_GROUP_TABLES).issubset(_table_names(pool))
    assert {"enabled", "avatar_icon"}.issubset(_columns(pool, "user_group"))
