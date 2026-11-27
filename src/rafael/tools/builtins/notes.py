"""Notas: ``create_note`` (escrita local, exige aprovação no perfil strict) e ``list_notes``."""

from __future__ import annotations

import sqlite3
import uuid
from typing import Any

from pydantic import Field

from rafael.core.clock import Clock, from_db, to_db
from rafael.storage.database import DatabaseAccess
from rafael.tools.registry import ToolContext, ToolInput, ToolResult, define_tool

MAX_TITLE = 200
MAX_BODY = 10_000


def _escape_like(value: str) -> str:
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")


class NotesRepository:
    def __init__(self, db: DatabaseAccess, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def create(self, user_id: str, title: str, body: str) -> dict[str, Any]:
        note_id = f"note_{uuid.uuid4().hex}"
        now = to_db(self._clock.now())
        await self._db.transaction(
            lambda c: c.execute(
                "INSERT INTO notes (id, user_id, title, body, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (note_id, user_id, title, body, now, now),
            )
        )
        return {"id": note_id, "title": title, "created_at": from_db(now).isoformat()}

    async def list_for_user(
        self, user_id: str, *, limit: int, query: str | None = None
    ) -> list[dict[str, Any]]:
        def run(conn: sqlite3.Connection) -> list[dict[str, Any]]:
            sql = "SELECT id, title, body, created_at FROM notes WHERE user_id=?"
            params: list[Any] = [user_id]
            if query:
                sql += " AND (title LIKE ? ESCAPE '\\' OR body LIKE ? ESCAPE '\\')"
                pattern = f"%{_escape_like(query)}%"
                params += [pattern, pattern]
            sql += " ORDER BY created_at DESC, id LIMIT ?"
            params.append(limit)
            return [
                {**dict(row), "created_at": from_db(row["created_at"]).isoformat()}
                for row in conn.execute(sql, params)
            ]

        return await self._db.run(run)


class CreateNoteInput(ToolInput):
    title: str = Field(min_length=1, max_length=MAX_TITLE, description="Título da nota")
    body: str = Field(default="", max_length=MAX_BODY, description="Conteúdo da nota")


class ListNotesInput(ToolInput):
    query: str | None = Field(default=None, max_length=100,
                              description="Texto a procurar no título ou conteúdo")
    limit: int = Field(default=20, ge=1, le=50)


def _preview_create(args: CreateNoteInput) -> str:
    return f"Criar nota \"{args.title}\" com {len(args.body)} caracteres de conteúdo."


@define_tool(
    name="create_note",
    description="Cria uma nota pessoal com título e conteúdo.",
    input_model=CreateNoteInput,
    effect_class="local_write",
    permissions={"notes:write"},
    data_access=("notes",),
    timeout_seconds=5,
    max_concurrency=2,
    preview=_preview_create,
)
async def create_note(args: CreateNoteInput, ctx: ToolContext) -> ToolResult:
    note = await NotesRepository(ctx.db, ctx.clock).create(ctx.user_id, args.title, args.body)
    return ToolResult(
        data={"note": note},
        summary=f"Nota \"{args.title}\" criada.",
        audit_details={"note_id": note["id"], "body_chars": len(args.body)},
    )


@define_tool(
    name="list_notes",
    description="Lista as notas do usuário, mais recentes primeiro, com busca opcional.",
    input_model=ListNotesInput,
    effect_class="read_only",
    permissions={"notes:read"},
    data_access=("notes",),
    timeout_seconds=5,
    max_concurrency=4,
)
async def list_notes(args: ListNotesInput, ctx: ToolContext) -> ToolResult:
    notes = await NotesRepository(ctx.db, ctx.clock).list_for_user(
        ctx.user_id, limit=args.limit, query=args.query
    )
    return ToolResult(
        data={"notes": notes, "count": len(notes)},
        summary=f"{len(notes)} nota(s) encontrada(s).",
        untrusted=True,
        audit_details={"count": len(notes)},
    )
