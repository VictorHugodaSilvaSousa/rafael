from __future__ import annotations

import asyncio
import sqlite3
import threading
from pathlib import Path

import pytest

from rafael.core.errors import StorageError
from rafael.storage.database import Database
from rafael.storage.migrations import (
    Migration,
    bundled_migrations,
    current_version,
    migrate,
)


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r["name"] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


async def test_migrations_apply_once_and_are_idempotent(db: Database) -> None:
    assert await current_version(db) == len(bundled_migrations())
    assert await migrate(db) == []
    tables = await db.run(_tables)
    assert {"sessions", "approval_requests", "audit_log", "auth_credentials"} <= tables


async def test_wal_and_foreign_keys_enabled(db: Database) -> None:
    mode = await db.run(lambda c: c.execute("PRAGMA journal_mode").fetchone()[0])
    fks = await db.run(lambda c: c.execute("PRAGMA foreign_keys").fetchone()[0])
    assert mode == "wal"
    assert fks == 1


async def test_failed_migration_leaves_no_partial_state(tmp_path: Path) -> None:
    database = Database(tmp_path / "m.db")
    await database.start()
    try:
        broken = [
            Migration(1, "0001_ok.sql", "CREATE TABLE a (x INTEGER);"),
            Migration(2, "0002_broken.sql",
                      "CREATE TABLE b (x INTEGER); INSERT INTO nao_existe VALUES (1);"),
        ]
        with pytest.raises(StorageError, match="0002_broken"):
            await migrate(database, broken)
        assert await current_version(database) == 1
        tables = await database.run(_tables)
        assert "a" in tables
        assert "b" not in tables  # rollback completo da migração 2
    finally:
        await database.stop()


async def test_modified_migration_is_detected(tmp_path: Path) -> None:
    database = Database(tmp_path / "m.db")
    await database.start()
    try:
        await migrate(database, [Migration(1, "0001_a.sql", "CREATE TABLE a (x INTEGER);")])
        tampered = [Migration(1, "0001_a.sql", "CREATE TABLE a (x INTEGER, y TEXT);")]
        with pytest.raises(StorageError, match="alterada"):
            await migrate(database, tampered)
    finally:
        await database.stop()


def test_migration_names_are_validated() -> None:
    with pytest.raises(StorageError):
        Migration(1, "0001_x'); DROP TABLE a;--.sql", "SELECT 1;")
    with pytest.raises(StorageError):
        Migration(2, "0001_mismatch.sql", "SELECT 1;")


async def test_interrupted_write_is_rolled_back(db: Database) -> None:
    """Uma exceção no meio da transação não deixa escrita parcial."""

    def partial_write(conn: sqlite3.Connection) -> None:
        conn.execute(
            "INSERT INTO auth_credentials (id, secret_hash, created_at) VALUES"
            " ('login', 'h', 't')"
        )
        raise RuntimeError("queda simulada no meio da escrita")

    with pytest.raises(RuntimeError, match="queda simulada"):
        await db.transaction(partial_write)
    count = await db.run(lambda c: c.execute("SELECT COUNT(*) FROM auth_credentials").fetchone())
    assert count[0] == 0
    # A conexão continua utilizável e fora de transação.
    assert await db.run(lambda c: c.in_transaction) is False


async def test_concurrent_transactions_are_serialized(db: Database) -> None:
    await db.run(lambda c: c.execute("CREATE TABLE counter (n INTEGER)"))
    await db.run(lambda c: c.execute("INSERT INTO counter VALUES (0)"))

    def increment(conn: sqlite3.Connection) -> None:
        (n,) = conn.execute("SELECT n FROM counter").fetchone()
        conn.execute("UPDATE counter SET n=?", (n + 1,))

    await asyncio.gather(*(db.transaction(increment) for _ in range(200)))
    (n,) = await db.run(lambda c: c.execute("SELECT n FROM counter").fetchone())
    assert n == 200


async def test_audit_log_is_append_only(db: Database) -> None:
    await db.transaction(lambda c: c.execute(
        "INSERT INTO audit_log (ts, event_type, status) VALUES ('t', 'x.y', 'ok')"
    ))
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        await db.transaction(lambda c: c.execute("UPDATE audit_log SET status='forjado'"))


async def test_stop_releases_thread_and_rejects_further_use(tmp_path: Path) -> None:
    database = Database(tmp_path / "s.db")
    await database.start()
    assert any(t.name.startswith("rafael-db") for t in threading.enumerate())
    await database.stop()
    assert not any(t.name.startswith("rafael-db") for t in threading.enumerate())
    with pytest.raises(StorageError):
        await database.run(lambda c: c.execute("SELECT 1"))
    await database.stop()  # idempotente
