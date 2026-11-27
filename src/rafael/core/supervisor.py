"""Supervisor de tarefas em segundo plano.

Toda task de longa duração nasce aqui: tem nome, falhas são registradas (nunca perdidas)
e o ``stop`` cancela e aguarda todas, com timeout. Não usamos threads daemon.
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from functools import partial
from typing import Any

from rafael.core.logging import get_logger

log = get_logger(__name__)


@dataclass(frozen=True, slots=True)
class TaskFailure:
    task_name: str
    error_type: str


class TaskSupervisor:
    name = "task_supervisor"

    def __init__(self, stop_timeout_seconds: float = 5.0) -> None:
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._failures: list[TaskFailure] = []
        self._stop_timeout = stop_timeout_seconds
        self._accepting = False

    @property
    def failures(self) -> tuple[TaskFailure, ...]:
        return tuple(self._failures)

    @property
    def active_tasks(self) -> tuple[str, ...]:
        return tuple(name for name, task in self._tasks.items() if not task.done())

    async def start(self) -> None:
        self._accepting = True

    def spawn(self, name: str, factory: Callable[[], Coroutine[Any, Any, None]]) -> None:
        if not self._accepting:
            raise RuntimeError("supervisor não está aceitando novas tarefas")
        if name in self._tasks and not self._tasks[name].done():
            raise ValueError(f"tarefa já em execução: {name}")
        task = asyncio.create_task(factory(), name=f"rafael:{name}")
        self._tasks[name] = task
        task.add_done_callback(partial(self._on_done, name))

    def _on_done(self, name: str, task: asyncio.Task[None]) -> None:
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            self._failures.append(TaskFailure(name, type(exc).__name__))
            log.error(
                "supervised_task_failed",
                task=name,
                error_type=type(exc).__name__,
                exc_info=(type(exc), exc, exc.__traceback__),
            )

    async def stop(self) -> None:
        self._accepting = False
        pending = [task for task in self._tasks.values() if not task.done()]
        for task in pending:
            task.cancel()
        if pending:
            _done, still_pending = await asyncio.wait(pending, timeout=self._stop_timeout)
            if still_pending:
                names = sorted(task.get_name() for task in still_pending)
                log.error("supervised_tasks_did_not_stop", tasks=names)
                raise TimeoutError(f"tarefas não terminaram: {names}")
        self._tasks.clear()
