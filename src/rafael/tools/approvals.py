"""Aprovação humana real para ações sensíveis.

Fluxo::

    executor recebe tool call do LLM
      → strip_model_approval_claims()   # "confirmed": true vira só um *pedido*
      → validação + política → REQUIRE_APPROVAL
      → ApprovalService.create()        # status=pending, hash do payload, expiração
      → humano autenticado vê a prévia e chama approve()/reject() com um HumanPrincipal
      → approve() devolve um grant de uso único (só o hash fica no banco)
      → executor chama consume(id, grant, payload)  # confere sessão, grant, hash, expiração
      → executa → record_result()

Garantias:

- **Uso único**: ``consume`` muda ``approved → consumed`` numa transação ``BEGIN IMMEDIATE``.
  Uma segunda tentativa falha.
- **Vínculo ao payload**: SHA-256 do JSON canônico de ``{tool, version, arguments}``.
  Qualquer alteração de argumento invalida a aprovação.
- **Expiração** curta (padrão: 5 min), contada da criação.
- **Isolamento**: só o usuário dono e a sessão de origem podem decidir ou consumir.
- **Auditoria** de cada transição, na mesma transação da mudança de estado.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict

from rafael.config.secrets import generate_token, hash_token, verify_token
from rafael.core.clock import Clock, from_db, to_db
from rafael.core.errors import (
    ApprovalAlreadyUsedError,
    ApprovalError,
    ApprovalExpiredError,
    ApprovalNotFoundError,
    ApprovalPayloadMismatchError,
    InputValidationError,
)
from rafael.core.result import Err, Ok
from rafael.security.sessions import HumanPrincipal
from rafael.storage.database import Database
from rafael.tools.audit import AuditEvent, AuditLog
from rafael.tools.schemas import MODEL_APPROVAL_CLAIM_KEYS, EffectClass

# Prévia pode conter o texto completo de uma mensagem a ser enviada (até 2.000 caracteres).
MAX_SUMMARY_CHARS = 2500
REINFORCED_CONFIRMATION = "CONFIRMAR"


class ReinforcedConfirmationRequiredError(ApprovalError):
    code = "reinforced_confirmation_required"
    default_public_message = (
        f"Ação destrutiva: digite {REINFORCED_CONFIRMATION} para confirmar a aprovação."
    )


class ApprovalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"
    EXPIRED = "expired"
    CONSUMED = "consumed"


def strip_model_approval_claims(arguments: Mapping[str, Any]) -> tuple[dict[str, Any], bool]:
    """Remove campos de "autoaprovação" vindos do modelo.

    Devolve ``(argumentos_limpos, modelo_alegou_aprovacao)``. A alegação é registrada
    como *pedido* de aprovação, nunca como aprovação.
    """
    clean: dict[str, Any] = {}
    claimed = False
    for key, value in arguments.items():
        if key.lower() in MODEL_APPROVAL_CLAIM_KEYS:
            claimed = True
            continue
        clean[key] = value
    return clean, claimed


def canonical_json(value: Any) -> str:
    try:
        return json.dumps(
            value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        )
    except (TypeError, ValueError) as exc:
        raise InputValidationError(f"payload não serializável: {type(exc).__name__}") from exc


def payload_hash(tool_name: str, tool_version: int, arguments: Mapping[str, Any]) -> str:
    canonical = canonical_json(
        {"tool": tool_name, "version": tool_version, "arguments": dict(arguments)}
    )
    return "sha256:" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ApprovalRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str
    session_id: str
    user_id: str
    tool_name: str
    tool_version: int
    arguments: dict[str, Any]
    summary: str
    effect_class: EffectClass
    payload_hash: str
    model_claimed_approval: bool
    tainted: bool
    status: ApprovalStatus
    created_at: datetime
    expires_at: datetime
    decided_by: str | None
    decided_at: datetime | None
    consumed_at: datetime | None
    execution_status: str | None
    execution_summary: str | None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> ApprovalRequest:
        def ts(value: str | None) -> datetime | None:
            return from_db(value) if value else None

        return cls(
            id=row["id"],
            session_id=row["session_id"],
            user_id=row["user_id"],
            tool_name=row["tool_name"],
            tool_version=row["tool_version"],
            arguments=json.loads(row["arguments_json"]),
            summary=row["summary"],
            effect_class=row["effect_class"],
            payload_hash=row["payload_hash"],
            model_claimed_approval=bool(row["model_claimed_approval"]),
            tainted=bool(row["tainted"]),
            status=ApprovalStatus(row["status"]),
            created_at=from_db(row["created_at"]),
            expires_at=from_db(row["expires_at"]),
            decided_by=row["decided_by"],
            decided_at=ts(row["decided_at"]),
            consumed_at=ts(row["consumed_at"]),
            execution_status=row["execution_status"],
            execution_summary=row["execution_summary"],
        )


@dataclass(frozen=True, slots=True)
class ApprovalGrant:
    """Entregue apenas ao fluxo do humano que aprovou; nunca ao LLM."""

    approval_id: str
    grant_token: str = field(repr=False)


class ApprovalService:
    def __init__(self, db: Database, clock: Clock, audit: AuditLog, ttl: timedelta) -> None:
        self._db = db
        self._clock = clock
        self._audit = audit
        self._ttl = ttl

    async def create(
        self,
        *,
        session_id: str,
        user_id: str,
        tool_name: str,
        tool_version: int,
        arguments: Mapping[str, Any],
        summary: str,
        effect_class: EffectClass,
        model_claimed_approval: bool = False,
        tainted: bool = False,
    ) -> ApprovalRequest:
        clean, claimed_now = strip_model_approval_claims(arguments)
        digest = payload_hash(tool_name, tool_version, clean)
        approval_id = f"apr_{uuid.uuid4().hex}"
        now = self._clock.now()
        claimed = model_claimed_approval or claimed_now

        def write(conn: sqlite3.Connection) -> sqlite3.Row:
            conn.execute(
                "INSERT INTO approval_requests (id, session_id, user_id, tool_name,"
                " tool_version, arguments_json, summary, effect_class, payload_hash,"
                " model_claimed_approval, tainted, status, created_at, expires_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending', ?, ?)",
                (
                    approval_id, session_id, user_id, tool_name, tool_version,
                    canonical_json(clean), summary[:MAX_SUMMARY_CHARS], effect_class, digest,
                    int(claimed), int(tainted), to_db(now), to_db(now + self._ttl),
                ),
            )
            self._audit.write(conn, AuditEvent(
                event_type="approval.created", status="pending", session_id=session_id,
                user_id=user_id, tool_name=tool_name, effect_class=effect_class,
                payload_hash=digest, approval_id=approval_id,
                details={"model_claimed_approval": claimed, "tainted": tainted},
            ))
            row: sqlite3.Row = conn.execute(
                "SELECT * FROM approval_requests WHERE id=?", (approval_id,)
            ).fetchone()
            return row

        return ApprovalRequest.from_row(await self._db.transaction(write))

    async def get(self, approval_id: str, *, user_id: str) -> ApprovalRequest:
        row = await self._db.run(
            lambda c: c.execute(
                "SELECT * FROM approval_requests WHERE id=? AND user_id=?", (approval_id, user_id)
            ).fetchone()
        )
        if row is None:
            raise ApprovalNotFoundError(approval_id)
        return ApprovalRequest.from_row(row)

    async def list_pending(self, *, user_id: str) -> list[ApprovalRequest]:
        now = to_db(self._clock.now())
        rows = await self._db.run(
            lambda c: c.execute(
                "SELECT * FROM approval_requests WHERE user_id=? AND status='pending'"
                " AND expires_at > ? ORDER BY created_at",
                (user_id, now),
            ).fetchall()
        )
        return [ApprovalRequest.from_row(row) for row in rows]

    # ------------------------------------------------------------------ decisão humana
    async def approve(self, approval_id: str, principal: HumanPrincipal, *,
                      confirmation: str | None = None) -> ApprovalGrant:
        """Aprova. Ações ``destructive`` exigem ``confirmation == REINFORCED_CONFIRMATION``,
        digitado pelo humano (aprovação reforçada)."""
        if not isinstance(principal, HumanPrincipal):
            raise ApprovalError("aprovação exige um humano autenticado")
        grant = generate_token()
        outcome = await self._db.transaction(
            lambda c: self._decide(c, approval_id, principal, ApprovalStatus.APPROVED, grant,
                                   confirmation)
        )
        if isinstance(outcome, Err):
            raise outcome.error
        return ApprovalGrant(approval_id, grant)

    async def reject(self, approval_id: str, principal: HumanPrincipal) -> None:
        if not isinstance(principal, HumanPrincipal):
            raise ApprovalError("rejeição exige um humano autenticado")
        outcome = await self._db.transaction(
            lambda c: self._decide(c, approval_id, principal, ApprovalStatus.REJECTED, None)
        )
        if isinstance(outcome, Err):
            raise outcome.error

    def _decide(
        self,
        conn: sqlite3.Connection,
        approval_id: str,
        principal: HumanPrincipal,
        new_status: ApprovalStatus,
        grant: str | None,
        confirmation: str | None = None,
    ) -> Ok[None] | Err[ApprovalError]:
        now = self._clock.now()
        row = conn.execute(
            "SELECT * FROM approval_requests WHERE id=? AND user_id=?",
            (approval_id, principal.user_id),
        ).fetchone()
        if row is None:
            return Err(ApprovalNotFoundError(approval_id))
        if row["status"] != ApprovalStatus.PENDING:
            return Err(ApprovalAlreadyUsedError(f"status atual: {row['status']}"))
        if from_db(row["expires_at"]) <= now:
            self._mark_expired(conn, row)
            return Err(ApprovalExpiredError(approval_id))
        if (new_status is ApprovalStatus.APPROVED and row["effect_class"] == "destructive"
                and confirmation != REINFORCED_CONFIRMATION):
            # Não muda o estado: o humano pode tentar de novo digitando a confirmação.
            return Err(ReinforcedConfirmationRequiredError(approval_id))
        conn.execute(
            "UPDATE approval_requests SET status=?, decided_by=?, decided_at=?, grant_hash=?"
            " WHERE id=? AND status='pending'",
            (
                new_status.value, f"{principal.user_id}:{principal.session_id}", to_db(now),
                hash_token(grant) if grant else None, approval_id,
            ),
        )
        self._audit.write(conn, AuditEvent(
            event_type=f"approval.{new_status.value}", status=new_status.value,
            session_id=row["session_id"], user_id=principal.user_id,
            tool_name=row["tool_name"], effect_class=row["effect_class"],
            payload_hash=row["payload_hash"], approval_id=approval_id,
            details={"decided_by_session": principal.session_id},
        ))
        return Ok(None)

    # ------------------------------------------------------------------ consumo
    async def consume(
        self,
        *,
        approval_id: str,
        grant_token: str,
        session_id: str,
        tool_name: str,
        tool_version: int,
        arguments: Mapping[str, Any],
    ) -> ApprovalRequest:
        """Valida e consome a aprovação (uso único). Lança ``ApprovalError`` se inválida."""
        clean, _ = strip_model_approval_claims(arguments)
        digest = payload_hash(tool_name, tool_version, clean)
        outcome = await self._db.transaction(
            lambda c: self._consume(c, approval_id, grant_token, session_id, digest)
        )
        if isinstance(outcome, Err):
            raise outcome.error
        return outcome.value

    def _consume(
        self,
        conn: sqlite3.Connection,
        approval_id: str,
        grant_token: str,
        session_id: str,
        digest: str,
    ) -> Ok[ApprovalRequest] | Err[ApprovalError]:
        now = self._clock.now()
        row = conn.execute("SELECT * FROM approval_requests WHERE id=?", (approval_id,)).fetchone()

        error: ApprovalError | None = None
        if row is None or row["session_id"] != session_id:
            error = ApprovalNotFoundError(approval_id)
        elif row["status"] in (ApprovalStatus.CONSUMED, ApprovalStatus.REJECTED,
                               ApprovalStatus.EXPIRED):
            error = ApprovalAlreadyUsedError(f"status atual: {row['status']}")
        elif row["status"] != ApprovalStatus.APPROVED:
            error = ApprovalError("ação ainda não aprovada por um humano")
        elif from_db(row["expires_at"]) <= now:
            self._mark_expired(conn, row)
            error = ApprovalExpiredError(approval_id)
        elif not row["grant_hash"] or not verify_token(grant_token, row["grant_hash"]):
            error = ApprovalError("grant inválido")
        elif row["payload_hash"] != digest:
            error = ApprovalPayloadMismatchError(approval_id)

        if error is None:
            cursor = conn.execute(
                "UPDATE approval_requests SET status='consumed', consumed_at=?"
                " WHERE id=? AND status='approved'",
                (to_db(now), approval_id),
            )
            if cursor.rowcount != 1:
                error = ApprovalAlreadyUsedError(approval_id)

        self._audit.write(conn, AuditEvent(
            event_type="approval.consume",
            status="consumed" if error is None else "refused",
            session_id=session_id,
            user_id=row["user_id"] if row is not None else None,
            tool_name=row["tool_name"] if row is not None else None,
            payload_hash=digest,
            approval_id=approval_id,
            error_code=error.code if error is not None else None,
        ))
        if error is not None:
            return Err(error)
        updated = conn.execute(
            "SELECT * FROM approval_requests WHERE id=?", (approval_id,)
        ).fetchone()
        return Ok(ApprovalRequest.from_row(updated))

    def _mark_expired(self, conn: sqlite3.Connection, row: sqlite3.Row) -> None:
        conn.execute(
            "UPDATE approval_requests SET status='expired' WHERE id=? AND status IN"
            " ('pending', 'approved')",
            (row["id"],),
        )

    async def record_result(self, approval_id: str, *, status: str, summary: str) -> None:
        await self._db.transaction(
            lambda c: c.execute(
                "UPDATE approval_requests SET execution_status=?, execution_summary=?"
                " WHERE id=? AND status='consumed'",
                (status, summary[:MAX_SUMMARY_CHARS], approval_id),
            )
        )

    async def expire_stale(self) -> int:
        now = to_db(self._clock.now())
        cursor = await self._db.transaction(
            lambda c: c.execute(
                "UPDATE approval_requests SET status='expired'"
                " WHERE status IN ('pending', 'approved') AND expires_at <= ?",
                (now,),
            )
        )
        return int(cursor.rowcount)
