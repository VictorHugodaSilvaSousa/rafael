"""Barramento de eventos em memória, por usuário, com filas limitadas.

Backpressure: cada assinante tem uma fila de tamanho fixo. Se ela enche (consumidor lento
ou travado), o assinante é **encerrado** em vez de acumular memória ou bloquear quem
publica. O WebSocket correspondente fecha e o dashboard reconecta.

Eventos carregam apenas IDs, status e resumos, nunca conteúdo de notas ou mensagens.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from rafael.core.clock import Clock
from rafael.core.logging import get_logger

log = get_logger(__name__)

DEFAULT_QUEUE_SIZE = 100


@dataclass(frozen=True, slots=True)
class Event:
    type: str
    user_id: str
    data: dict[str, Any]
    ts: datetime

    def to_json(self) -> dict[str, Any]:
        return {"type": self.type, "ts": self.ts.isoformat(), "data": self.data}


@dataclass(eq=False)
class Subscription:
    user_id: str
    queue: asyncio.Queue[Event]
    closed: bool = False
    overflowed: bool = False
    _bus: EventBus | None = field(default=None, repr=False)

    async def get(self) -> Event:
        return await self.queue.get()

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            if self._bus is not None:
                self._bus._unsubscribe(self)


class EventBus:
    def __init__(self, clock: Clock, *, queue_size: int = DEFAULT_QUEUE_SIZE) -> None:
        self._clock = clock
        self._queue_size = queue_size
        self._subs: dict[str, set[Subscription]] = defaultdict(set)

    def subscribe(self, user_id: str) -> Subscription:
        sub = Subscription(user_id, asyncio.Queue(maxsize=self._queue_size), _bus=self)
        self._subs[user_id].add(sub)
        return sub

    def _unsubscribe(self, sub: Subscription) -> None:
        subs = self._subs.get(sub.user_id)
        if subs is not None:
            subs.discard(sub)
            if not subs:
                del self._subs[sub.user_id]

    def subscriber_count(self, user_id: str | None = None) -> int:
        if user_id is not None:
            return len(self._subs.get(user_id, ()))
        return sum(len(s) for s in self._subs.values())

    def publish(self, type_: str, user_id: str, data: dict[str, Any]) -> None:
        event = Event(type_, user_id, data, self._clock.now())
        for sub in list(self._subs.get(user_id, ())):
            try:
                sub.queue.put_nowait(event)
            except asyncio.QueueFull:
                sub.overflowed = True
                sub.close()
                log.warning("event_subscriber_dropped", reason="queue_full", event_type=type_)
