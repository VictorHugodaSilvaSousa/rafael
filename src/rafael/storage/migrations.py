"""Migrações SQL versionadas.

Arquivos ``storage/sql/NNNN_nome.sql`` são aplicados em ordem, cada um numa transação
própria junto com o registro em ``schema_version`` (versão + SHA-256 do arquivo).
Uma migração já aplicada cujo conteúdo mudou é tratada como erro (detecção de adulteração).
"""

from __future__ import annotations

import hashlib
import re
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from importlib import resources

from rafael.core.errors import StorageError
from rafael.core.logging import get_logger
from rafael.storage.database import Database

log = get_logger(__name__)

_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")


@dataclass(frozen=True, slots=True)
class Migration:
    version: int
    name: str
    sql: str

    def __post_init__(self) -> None:
        match = _NAME.match(self.name)
        if match is None or int(match.group(1)) != self.version:
            raise StorageError(f"nome de migração inválido: {self.name!r}")

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode("utf-8")).hexdigest()


def bundled_migrations() -> list[Migration]:
    found: list[Migration] = []
    for entry in resources.files("rafael.storage.sql").iterdir():
        match = _NAME.match(entry.name)
        if match:
            found.append(Migration(int(match.group(1)), entry.name, entry.read_text("utf-8")))
    found.sort(key=lambda m: m.version)
    versions = [m.version for m in found]
    if versions != list(range(1, len(found) + 1)):
        raise StorageError(f"sequência de migrações inválida: {versions}")
    return found


def _ensure_version_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_version ("
        " version INTEGER PRIMARY KEY, name TEXT NOT NULL, checksum TEXT NOT NULL,"
        " applied_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')))"
    )


def _apply(conn: sqlite3.Connection, migrations: Sequence[Migration]) -> list[int]:
    _ensure_version_table(conn)
    applied = {
        row["version"]: row["checksum"]
        for row in conn.execute("SELECT version, checksum FROM schema_version")
    }
    newly_applied: list[int] = []
    for migration in migrations:
        if migration.version in applied:
            if applied[migration.version] != migration.checksum:
                raise StorageError(f"migração {migration.name} foi alterada após ser aplicada")
            continue
        # executescript faz COMMIT implícito antes de rodar, por isso abrimos a
        # transação dentro do próprio script. Em erro, desfazemos manualmente.
        # Valores interpolados são internos e validados: versão int, nome casado com
        # _NAME (só [a-z0-9_]), checksum hexadecimal. Nada vem do usuário.
        values = f"({migration.version}, '{migration.name}', '{migration.checksum}')"
        record = "INSERT INTO schema_version (version, name, checksum) VALUES " + values  # noqa: S608  # nosec B608
        script = f"BEGIN IMMEDIATE;\n{migration.sql}\n;{record};\nCOMMIT;"
        try:
            conn.executescript(script)
        except sqlite3.Error as exc:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise StorageError(f"falha ao aplicar {migration.name}: {exc}") from exc
        newly_applied.append(migration.version)
    return newly_applied


async def migrate(db: Database, migrations: Sequence[Migration] | None = None) -> list[int]:
    """Aplica migrações pendentes; devolve as versões aplicadas nesta chamada."""
    selected = list(migrations) if migrations is not None else bundled_migrations()
    applied = await db.run(lambda conn: _apply(conn, selected))
    if applied:
        log.info("migrations_applied", versions=applied)
    return applied


async def current_version(db: Database) -> int:
    def query(conn: sqlite3.Connection) -> int:
        _ensure_version_table(conn)
        row = conn.execute("SELECT COALESCE(MAX(version), 0) AS v FROM schema_version").fetchone()
        return int(row["v"])

    return await db.run(query)
