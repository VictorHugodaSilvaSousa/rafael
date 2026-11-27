"""Lembretes: ``create_reminder`` e ``list_reminders``.

O MVP apenas armazena os lembretes. O aviso de lembrete vencido (evento no dashboard)
chega na Fase 3, usando ``RemindersRepository.due``.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta
from typing import Any

from pydantic import AwareDatetime, Field

from rafael.core.clock import Clock, from_db, to_db
from rafael.core.errors import InputValidationError
from rafael.storage.database import DatabaseAccess
from rafael.tools.registry import ToolContext, ToolInput, ToolResult, define_tool

MAX_TEXT = 500
MAX_HORIZON = timedelta(days=5 * 365)


class RemindersRepository:
    def __init__(self, db: DatabaseAccess, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def create(self, user_id: str, text: str, due_at: datetime) -> dict[str, Any]:
        reminder_id = f"rem_{uuid.uuid4().hex}"
        now = to_db(self._clock.now())
        await self._db.transaction(
            lambda c: c.execute(
                "INSERT INTO reminders (id, user_id, text, due_at, created_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (reminder_id, user_id, text, to_db(due_at), now),
            )
        )
        return {"id": reminder_id, "text": text, "due_at": due_at.isoformat()}

    async def list_for_user(
        self, user_id: str, *, limit: int, include_done: bool
    ) -> list[dict[str, Any]]:
        def run(conn: sqlite3.Connection) -> list[dict[str, Any]]:
            sql = "SELECT id, text, due_at, status FROM reminders WHERE user_id=?"
            if not include_done:
                sql += " AND status='pending'"
            sql += " ORDER BY due_at, id LIMIT ?"
            return [
                {**dict(row), "due_at": from_db(row["due_at"]).isoformat()}
                for row in conn.execute(sql, (user_id, limit))
            ]

        return await self._db.run(run)

    async def due(self, now: datetime, *, limit: int = 100) -> list[dict[str, Any]]:
        def run(conn: sqlite3.Connection) -> list[dict[str, Any]]:
            rows = conn.execute(
                "SELECT id, user_id, text, due_at FROM reminders"
                " WHERE status='pending' AND due_at <= ? ORDER BY due_at LIMIT ?",
                (to_db(now), limit),
            )
            return [dict(row) for row in rows]

        return await self._db.run(run)

    async def mark_fired(self, reminder_id: str) -> bool:
        now = to_db(self._clock.now())
        cursor = await self._db.transaction(
            lambda c: c.execute(
                "UPDATE reminders SET status='fired', fired_at=? WHERE id=? AND status='pending'",
                (now, reminder_id),
            )
        )
        return bool(cursor.rowcount == 1)


class CreateReminderInput(ToolInput):
    text: str = Field(min_length=1, max_length=MAX_TEXT, description="O que lembrar")
    due_at: AwareDatetime = Field(
        description="Quando lembrar, em ISO-8601 com fuso (ex.: 2026-10-05T18:00:00-03:00)"
    )


class ListRemindersInput(ToolInput):
    include_done: bool = False
    limit: int = Field(default=20, ge=1, le=50)


def _precheck_create(args: CreateReminderInput, clock: Clock) -> None:
    now = clock.now()
    if args.due_at <= now:
        raise InputValidationError("due_at no passado",
                                   public_message="O horário do lembrete já passou.")
    if args.due_at - now > MAX_HORIZON:
        raise InputValidationError("due_at longe demais",
                                   public_message="Lembretes podem ser no máximo 5 anos à frente.")


def _preview_create(args: CreateReminderInput) -> str:
    return f"Criar lembrete \"{args.text}\" para {args.due_at.isoformat()}."


@define_tool(
    name="create_reminder",
    description="Cria um lembrete para uma data e hora futuras.",
    input_model=CreateReminderInput,
    effect_class="local_write",
    permissions={"reminders:write"},
    data_access=("reminders",),
    timeout_seconds=5,
    max_concurrency=2,
    preview=_preview_create,
    precheck=_precheck_create,
)
async def create_reminder(args: CreateReminderInput, ctx: ToolContext) -> ToolResult:
    reminder = await RemindersRepository(ctx.db, ctx.clock).create(
        ctx.user_id, args.text, args.due_at
    )
    return ToolResult(
        data={"reminder": reminder},
        summary=f"Lembrete criado para {args.due_at.isoformat()}.",
        audit_details={"reminder_id": reminder["id"]},
    )


@define_tool(
    name="list_reminders",
    description="Lista lembretes do usuário por data; por padrão só os pendentes.",
    input_model=ListRemindersInput,
    effect_class="read_only",
    permissions={"reminders:read"},
    data_access=("reminders",),
    timeout_seconds=5,
    max_concurrency=4,
)
async def list_reminders(args: ListRemindersInput, ctx: ToolContext) -> ToolResult:
    reminders = await RemindersRepository(ctx.db, ctx.clock).list_for_user(
        ctx.user_id, limit=args.limit, include_done=args.include_done
    )
    return ToolResult(
        data={"reminders": reminders, "count": len(reminders)},
        summary=f"{len(reminders)} lembrete(s).",
        untrusted=True,
        audit_details={"count": len(reminders)},
    )
