"""Retenção: apaga periodicamente memórias vencidas e conversas antigas.

Roda como tarefa supervisionada. Uma passada logo na inicialização e depois a cada intervalo.
"""

from __future__ import annotations

import asyncio
from datetime import timedelta

from rafael.core.clock import Clock
from rafael.core.errors import RafaelError
from rafael.core.logging import get_logger
from rafael.core.supervisor import TaskSupervisor
from rafael.memory.repository import ChatHistoryRepository, MemoryRepository
from rafael.storage.database import Database

log = get_logger(__name__)


class RetentionJob:
    name = "retention"

    def __init__(self, *, db: Database, clock: Clock, supervisor: TaskSupervisor,
                 chat_retention_days: int, interval_seconds: float = 3600.0) -> None:
        self._memories = MemoryRepository(db, clock)
        self._chats = ChatHistoryRepository(db, clock)
        self._clock = clock
        self._supervisor = supervisor
        self._chat_retention = timedelta(days=chat_retention_days)
        self._interval = interval_seconds

    async def start(self) -> None:
        self._supervisor.spawn(self.name, self._loop)

    async def stop(self) -> None:
        return None

    async def run_once(self) -> dict[str, int]:
        memories = await self._memories.purge_expired()
        chats = await self._chats.purge_older_than(self._clock.now() - self._chat_retention)
        return {"memories": memories, "chat_messages": chats}

    async def _loop(self) -> None:
        while True:
            try:
                removed = await self.run_once()
            except RafaelError as exc:
                log.error("retention_failed", error_code=exc.code, exc_info=True)
            else:
                if any(removed.values()):
                    log.info("retention_purged", **removed)
            await asyncio.sleep(self._interval)
