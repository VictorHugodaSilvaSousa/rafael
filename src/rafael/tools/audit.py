"""Trilha de auditoria (tabela ``audit_log``, append-only).

Separada dos logs de diagnóstico. Registra IDs, hashes, decisões e status, nunca o
conteúdo de notas ou mensagens. ``details`` aceita apenas valores escalares e passa pelo
redator.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from rafael.core.clock import Clock, to_db
from rafael.core.logging import correlation_id_var, session_id_var, tool_call_id_var
from rafael.security.redaction import Redactor
from rafael.storage.database import Database

Scalar = str | int | float | bool | None


class AuditEvent(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    event_type: str = Field(pattern=r"^[a-z][a-z0-9_.]{2,63}$")
    status: str
    session_id: str | None = None
    user_id: str | None = None
    correlation_id: str | None = None
    tool_call_id: str | None = None
    tool_name: str | None = None
    effect_class: str | None = None
    payload_hash: str | None = None
    decision: str | None = None
    error_code: str | None = None
    duration_ms: float | None = None
    approval_id: str | None = None
    details: dict[str, Scalar] = Field(default_factory=dict)


class AuditLog:
    def __init__(self, db: Database, clock: Clock, redactor: Redactor) -> None:
        self._db = db
        self._clock = clock
        self._redactor = redactor

    def write(self, conn: sqlite3.Connection, event: AuditEvent) -> None:
        """Grava usando uma conexão já em transação (atômico com a operação auditada)."""
        details = self._redactor.redact(event.details)
        conn.execute(
            "INSERT INTO audit_log (ts, event_type, correlation_id, session_id, user_id,"
            " tool_call_id, tool_name, effect_class, payload_hash, decision, status,"
            " error_code, duration_ms, approval_id, details_json)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                to_db(self._clock.now()),
                event.event_type,
                event.correlation_id or correlation_id_var.get(),
                event.session_id or session_id_var.get(),
                event.user_id,
                event.tool_call_id or tool_call_id_var.get(),
                event.tool_name,
                event.effect_class,
                event.payload_hash,
                event.decision,
                event.status,
                event.error_code,
                event.duration_ms,
                event.approval_id,
                json.dumps(details, ensure_ascii=False, sort_keys=True),
            ),
        )

    async def record(self, event: AuditEvent) -> None:
        await self._db.transaction(lambda conn: self.write(conn, event))

    async def recent(
        self, *, limit: int = 100, session_id: str | None = None, user_id: str | None = None
    ) -> list[dict[str, Any]]:
        limit = max(1, min(limit, 1000))
        # SQL fixo: filtro ausente (None) não restringe.
        sql = (
            "SELECT * FROM audit_log WHERE (? IS NULL OR session_id = ?)"
            " AND (? IS NULL OR user_id = ?) ORDER BY id DESC LIMIT ?"
        )
        params = (session_id, session_id, user_id, user_id, limit)

        def query(conn: sqlite3.Connection) -> list[dict[str, Any]]:
            rows = conn.execute(sql, params).fetchall()
            records = []
            for row in rows:
                record = dict(row)
                record["details"] = json.loads(record.pop("details_json"))
                records.append(record)
            return records

        return await self._db.run(query)
