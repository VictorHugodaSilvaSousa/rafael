"""Avisa sobre lembretes vencidos publicando ``reminder.due`` no EventBus.

Roda como tarefa supervisionada (``TaskSupervisor``), sem thread própria. Cada lembrete é
marcado ``fired`` antes de publicar, então não há aviso duplicado entre ciclos.
"""

from __future__ import annotations

import asyncio

from rafael.core.clock import Clock
from rafael.core.errors import RafaelError
from rafael.core.events import EventBus
from rafael.core.logging import get_logger
from rafael.core.supervisor import TaskSupervisor
from rafael.storage.database import Database
from rafael.tools.builtins.reminders import RemindersRepository

log = get_logger(__name__)


class ReminderScheduler:
    name = "reminder_scheduler"

    def __init__(
        self,
        *,
        db: Database,
        clock: Clock,
        events: EventBus,
        supervisor: TaskSupervisor,
        interval_seconds: float = 30.0,
    ) -> None:
        self._repo = RemindersRepository(db, clock)
        self._clock = clock
        self._events = events
        self._supervisor = supervisor
        self._interval = interval_seconds

    async def start(self) -> None:
        self._supervisor.spawn(self.name, self._loop)

    async def stop(self) -> None:
        # A tarefa é cancelada pelo supervisor, que para depois deste componente.
        return None

    async def tick(self) -> int:
        fired = 0
        for item in await self._repo.due(self._clock.now()):
            if await self._repo.mark_fired(item["id"]):
                self._events.publish("reminder.due", item["user_id"], {
                    "reminder_id": item["id"], "text": item["text"], "due_at": item["due_at"],
                })
                fired += 1
        return fired

    async def _loop(self) -> None:
        while True:
            try:
                fired = await self.tick()
            except RafaelError as exc:
                # Falha transitória (ex.: banco ocupado): registra e tenta no próximo ciclo.
                log.error("reminder_tick_failed", error_code=exc.code, exc_info=True)
            else:
                if fired:
                    log.info("reminders_fired", count=fired)
            await asyncio.sleep(self._interval)
