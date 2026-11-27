"""Ciclo de vida ordenado dos componentes.

- ``start`` inicia na ordem de registro; se um componente falha, os já iniciados são
  parados em ordem reversa e o erro original é relançado.
- ``stop`` para em ordem reversa, cada um com timeout. Falhas são registradas com contexto
  e reportadas ao final em um ``ExceptionGroup``. Nada é engolido em silêncio.
"""

from __future__ import annotations

import asyncio
from types import TracebackType
from typing import Protocol

from rafael.core.logging import get_logger

log = get_logger(__name__)


class Component(Protocol):
    name: str

    async def start(self) -> None: ...

    async def stop(self) -> None: ...


class Lifecycle:
    def __init__(self, stop_timeout_seconds: float = 10.0) -> None:
        self._components: list[Component] = []
        self._started: list[Component] = []
        self._stop_timeout = stop_timeout_seconds

    def add(self, component: Component) -> None:
        if self._started:
            raise RuntimeError("não é possível adicionar componentes após o start")
        self._components.append(component)

    @property
    def running(self) -> bool:
        return bool(self._started)

    async def start(self) -> None:
        for component in self._components:
            try:
                await component.start()
            except BaseException:
                log.error("component_start_failed", component=component.name, exc_info=True)
                await self._stop_started(suppress=True)
                raise
            self._started.append(component)
            log.info("component_started", component=component.name)

    async def stop(self) -> None:
        await self._stop_started(suppress=False)

    async def _stop_started(self, *, suppress: bool) -> None:
        errors: list[Exception] = []
        while self._started:
            component = self._started.pop()
            try:
                async with asyncio.timeout(self._stop_timeout):
                    await component.stop()
            except TimeoutError as exc:
                log.error("component_stop_timeout", component=component.name)
                errors.append(exc)
            except Exception as exc:
                log.error("component_stop_failed", component=component.name, exc_info=True)
                errors.append(exc)
            else:
                log.info("component_stopped", component=component.name)
        if errors and not suppress:
            raise ExceptionGroup("falha ao parar componentes", errors)

    async def __aenter__(self) -> Lifecycle:
        await self.start()
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        tb: TracebackType | None,
    ) -> None:
        await self.stop()
