"""Persistência da memória pessoal e do histórico de conversas (SQLite, transacional).

Toda mudança na memória grava, **na mesma transação**, uma linha em ``memory_history`` com
ação, autor, categoria e impressão digital do conteúdo. O conteúdo em si nunca vai para o
histórico, então apagar uma memória a remove de verdade.
"""

from __future__ import annotations

import sqlite3
import uuid
from datetime import datetime, timedelta
from typing import Any

from rafael import __version__
from rafael.core.clock import Clock, from_db, to_db
from rafael.core.errors import InputValidationError, NotFoundError
from rafael.memory.models import (
    MAX_MEMORIES_PER_USER,
    MemoryCategory,
    MemoryHistoryEntry,
    MemoryItem,
    MemorySettings,
)
from rafael.memory.privacy import sanitize_memory_text
from rafael.security.redaction import fingerprint
from rafael.storage.database import DatabaseAccess

EXPORT_FORMAT = "rafael.memory.v1"


def _item(row: sqlite3.Row) -> MemoryItem:
    return MemoryItem(
        id=row["id"], category=MemoryCategory(row["category"]), content=row["content"],
        source=row["source"], created_at=from_db(row["created_at"]),
        updated_at=from_db(row["updated_at"]),
    )


class MemoryRepository:
    def __init__(self, db: DatabaseAccess, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    # ------------------------------------------------------------------ configurações
    async def get_settings(self, user_id: str) -> MemorySettings:
        row = await self._db.run(lambda c: c.execute(
            "SELECT enabled, retention_days, allow_remote FROM memory_settings WHERE user_id=?",
            (user_id,)).fetchone())
        if row is None:
            return MemorySettings()
        return MemorySettings(enabled=bool(row["enabled"]), retention_days=row["retention_days"],
                              allow_remote=bool(row["allow_remote"]))

    async def update_settings(self, user_id: str, settings: MemorySettings,
                              *, actor: str) -> MemorySettings:
        now = to_db(self._clock.now())

        def write(conn: sqlite3.Connection) -> None:
            conn.execute(
                "INSERT INTO memory_settings (user_id, enabled, retention_days, allow_remote,"
                " updated_at) VALUES (?, ?, ?, ?, ?) ON CONFLICT(user_id) DO UPDATE SET"
                " enabled=excluded.enabled, retention_days=excluded.retention_days,"
                " allow_remote=excluded.allow_remote, updated_at=excluded.updated_at",
                (user_id, int(settings.enabled), settings.retention_days,
                 int(settings.allow_remote), now))
            self._history(conn, user_id, "settings_changed", actor, now)

        await self._db.transaction(write)
        return settings

    # ------------------------------------------------------------------ itens
    async def add(self, user_id: str, category: MemoryCategory, content: str,
                  *, source: str, actor: str) -> MemoryItem:
        text = sanitize_memory_text(content)
        fp = fingerprint(text.casefold())
        memory_id = f"mem_{uuid.uuid4().hex}"
        now = to_db(self._clock.now())

        def write(conn: sqlite3.Connection) -> sqlite3.Row:
            existing = conn.execute(
                "SELECT id FROM memories WHERE user_id=? AND content_fp=?", (user_id, fp)
            ).fetchone()
            if existing is not None:
                # Mesma memória de novo: só renova (não duplica).
                conn.execute("UPDATE memories SET updated_at=?, category=? WHERE id=?",
                             (now, category.value, existing["id"]))
                self._history(conn, user_id, "updated", actor, now, existing["id"],
                              category.value, fp)
                row_id = existing["id"]
            else:
                (count,) = conn.execute("SELECT COUNT(*) FROM memories WHERE user_id=?",
                                        (user_id,)).fetchone()
                if count >= MAX_MEMORIES_PER_USER:
                    raise InputValidationError(
                        "limite de memórias",
                        public_message=f"Limite de {MAX_MEMORIES_PER_USER} memórias atingido; "
                        "apague algumas antes.")
                conn.execute(
                    "INSERT INTO memories (id, user_id, category, content, content_fp, source,"
                    " created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    (memory_id, user_id, category.value, text, fp, source, now, now))
                self._history(conn, user_id, "created", actor, now, memory_id,
                              category.value, fp)
                row_id = memory_id
            row: sqlite3.Row = conn.execute("SELECT * FROM memories WHERE id=?",
                                            (row_id,)).fetchone()
            return row

        return _item(await self._db.transaction(write))

    async def list_items(self, user_id: str, *, category: MemoryCategory | None = None,
                         limit: int = MAX_MEMORIES_PER_USER) -> list[MemoryItem]:
        cat = category.value if category is not None else None

        def query(conn: sqlite3.Connection) -> list[sqlite3.Row]:
            return conn.execute(
                "SELECT * FROM memories WHERE user_id=? AND (? IS NULL OR category=?)"
                " ORDER BY updated_at DESC, id LIMIT ?",
                (user_id, cat, cat, limit)).fetchall()

        return [_item(row) for row in await self._db.run(query)]

    async def delete(self, user_id: str, memory_id: str, *, actor: str) -> None:
        now = to_db(self._clock.now())

        def write(conn: sqlite3.Connection) -> bool:
            row = conn.execute("SELECT category, content_fp FROM memories WHERE id=? AND"
                               " user_id=?", (memory_id, user_id)).fetchone()
            if row is None:
                return False
            conn.execute("DELETE FROM memories WHERE id=?", (memory_id,))
            self._history(conn, user_id, "deleted", actor, now, memory_id, row["category"],
                          row["content_fp"])
            return True

        if not await self._db.transaction(write):
            raise NotFoundError(f"memória {memory_id}", public_message="Memória não encontrada.")

    async def delete_all(self, user_id: str, *, actor: str) -> int:
        now = to_db(self._clock.now())

        def write(conn: sqlite3.Connection) -> int:
            cursor = conn.execute("DELETE FROM memories WHERE user_id=?", (user_id,))
            self._history(conn, user_id, "deleted_all", actor, now)
            return int(cursor.rowcount)

        return await self._db.transaction(write)

    async def export(self, user_id: str, *, actor: str) -> dict[str, Any]:
        settings = await self.get_settings(user_id)
        items = await self.list_items(user_id)
        now = self._clock.now()
        await self._db.transaction(
            lambda c: self._history(c, user_id, "exported", actor, to_db(now)))
        return {
            "format": EXPORT_FORMAT,
            "rafael_version": __version__,
            "exported_at": now.isoformat(),
            "settings": settings.model_dump(),
            "memories": [item.model_dump(mode="json") for item in items],
        }

    async def history(self, user_id: str, *, limit: int = 100) -> list[MemoryHistoryEntry]:
        rows = await self._db.run(lambda c: c.execute(
            "SELECT * FROM memory_history WHERE user_id=? ORDER BY id DESC LIMIT ?",
            (user_id, max(1, min(limit, 500)))).fetchall())
        return [MemoryHistoryEntry(action=r["action"], actor=r["actor"],
                                   memory_id=r["memory_id"], category=r["category"],
                                   content_fp=r["content_fp"], ts=from_db(r["ts"]))
                for r in rows]

    # ------------------------------------------------------------------ retenção
    async def purge_expired(self) -> int:
        """Apaga memórias não atualizadas há mais de ``retention_days`` (por usuário)."""
        now = self._clock.now()
        now_db = to_db(now)

        def write(conn: sqlite3.Connection) -> int:
            removed = 0
            users = conn.execute(
                "SELECT DISTINCT m.user_id, COALESCE(s.retention_days, ?) AS days FROM memories m"
                " LEFT JOIN memory_settings s ON s.user_id = m.user_id",
                (MemorySettings().retention_days,)).fetchall()
            for user in users:
                cutoff = to_db(now - timedelta(days=int(user["days"])))
                expired = conn.execute(
                    "SELECT id, category, content_fp FROM memories WHERE user_id=?"
                    " AND updated_at < ?", (user["user_id"], cutoff)).fetchall()
                for row in expired:
                    conn.execute("DELETE FROM memories WHERE id=?", (row["id"],))
                    self._history(conn, user["user_id"], "expired", "system:retention", now_db,
                                  row["id"], row["category"], row["content_fp"])
                removed += len(expired)
            return removed

        return await self._db.transaction(write)

    @staticmethod
    def _history(conn: sqlite3.Connection, user_id: str, action: str, actor: str, ts: str,
                 memory_id: str | None = None, category: str | None = None,
                 content_fp: str | None = None) -> None:
        conn.execute(
            "INSERT INTO memory_history (user_id, memory_id, action, actor, category, content_fp,"
            " ts) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (user_id, memory_id, action, actor, category, content_fp, ts))


class ChatHistoryRepository:
    """Histórico persistente de conversas (apenas mensagens do usuário e respostas finais)."""

    def __init__(self, db: DatabaseAccess, clock: Clock) -> None:
        self._db = db
        self._clock = clock

    async def append(self, user_id: str, session_id: str, role: str, content: str) -> None:
        now = to_db(self._clock.now())
        await self._db.transaction(lambda c: c.execute(
            "INSERT INTO chat_messages (user_id, session_id, role, content, created_at)"
            " VALUES (?, ?, ?, ?, ?)", (user_id, session_id, role, content, now)))

    async def recent(self, user_id: str, session_id: str, *, limit: int) -> list[dict[str, str]]:
        rows = await self._db.run(lambda c: c.execute(
            "SELECT role, content, created_at FROM ("
            " SELECT id, role, content, created_at FROM chat_messages"
            " WHERE user_id=? AND session_id=? ORDER BY id DESC LIMIT ?) ORDER BY id",
            (user_id, session_id, limit)).fetchall())
        return [{"role": r["role"], "content": r["content"],
                 "created_at": from_db(r["created_at"]).isoformat()} for r in rows]

    async def sessions(self, user_id: str, *, limit: int = 30) -> list[dict[str, Any]]:
        rows = await self._db.run(lambda c: c.execute(
            "SELECT session_id, COUNT(*) AS messages, MAX(created_at) AS last_at,"
            " (SELECT content FROM chat_messages f WHERE f.user_id = m.user_id AND"
            "  f.session_id = m.session_id AND f.role = 'user' ORDER BY f.id LIMIT 1) AS title"
            " FROM chat_messages m WHERE user_id=? GROUP BY session_id"
            " ORDER BY last_at DESC LIMIT ?", (user_id, limit)).fetchall())
        return [{"session_id": r["session_id"], "messages": r["messages"],
                 "last_at": from_db(r["last_at"]).isoformat(),
                 "title": (r["title"] or "")[:80]} for r in rows]

    async def delete_all(self, user_id: str) -> int:
        cursor = await self._db.transaction(
            lambda c: c.execute("DELETE FROM chat_messages WHERE user_id=?", (user_id,)))
        return int(cursor.rowcount)

    async def purge_older_than(self, cutoff: datetime) -> int:
        cursor = await self._db.transaction(
            lambda c: c.execute("DELETE FROM chat_messages WHERE created_at < ?",
                                (to_db(cutoff),)))
        return int(cursor.rowcount)
