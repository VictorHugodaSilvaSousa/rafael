"""Ações sensíveis no sistema (programas, Lixeira, energia) atrás de um backend injetável.

As ferramentas só falam com ``SystemActions``. O backend real é ``WindowsBackend``; nos
testes, um backend falso registra as chamadas. Nada aqui decide permissão: isso é papel do
executor e da aprovação humana.
"""

from __future__ import annotations

import asyncio
import difflib
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Protocol

from rafael.core.clock import Clock
from rafael.core.errors import InputValidationError
from rafael.core.logging import get_logger

log = get_logger(__name__)

CATALOG_TTL = timedelta(minutes=10)


class SystemBackend(Protocol):
    supported: bool

    def discover_apps(self) -> list[dict[str, str]]: ...

    def launch_app(self, app_id: str) -> None: ...

    def recycle_bin_available(self, path: Path) -> bool: ...

    def move_to_recycle_bin(self, path: Path) -> None: ...

    def schedule_shutdown(self, *, restart: bool, delay_seconds: int, message: str) -> None: ...

    def abort_shutdown(self) -> bool: ...


class WindowsBackend:
    """Delegação fina para ``system.windows`` (importado só quando usado)."""

    def __init__(self) -> None:
        from rafael.system import windows

        self._w = windows
        self.supported = windows.IS_WINDOWS

    def discover_apps(self) -> list[dict[str, str]]:
        return self._w.discover_apps()

    def launch_app(self, app_id: str) -> None:
        self._w.launch_app(app_id)

    def recycle_bin_available(self, path: Path) -> bool:
        return self._w.recycle_bin_available(path)

    def move_to_recycle_bin(self, path: Path) -> None:
        self._w.move_to_recycle_bin(path)

    def schedule_shutdown(self, *, restart: bool, delay_seconds: int, message: str) -> None:
        self._w.schedule_shutdown(restart=restart, delay_seconds=delay_seconds, message=message)

    def abort_shutdown(self) -> bool:
        return self._w.abort_shutdown()


@dataclass(frozen=True, slots=True)
class App:
    name: str
    app_id: str


@dataclass(frozen=True, slots=True)
class PendingShutdown:
    restart: bool
    at: datetime


class SystemActions:
    def __init__(self, backend: SystemBackend, clock: Clock, *,
                 shutdown_delay_seconds: int) -> None:
        self.backend = backend
        self._clock = clock
        self.shutdown_delay_seconds = shutdown_delay_seconds
        self._catalog: list[App] = []
        self._catalog_at: datetime | None = None
        self._lock = asyncio.Lock()
        self.pending_shutdown: PendingShutdown | None = None

    @property
    def supported(self) -> bool:
        return self.backend.supported

    def _require_supported(self) -> None:
        if not self.supported:
            raise InputValidationError("plataforma sem suporte",
                                       public_message="Esta ação só está disponível no Windows.")

    # ------------------------------------------------------------------ programas
    async def apps(self, *, refresh: bool = False) -> list[App]:
        self._require_supported()
        async with self._lock:
            now = self._clock.now()
            stale = self._catalog_at is None or now - self._catalog_at > CATALOG_TTL
            if refresh or stale:
                raw = await asyncio.to_thread(self.backend.discover_apps)
                seen: dict[str, App] = {}
                for item in raw:
                    app = App(item["name"].strip()[:200], item["app_id"].strip())
                    if app.name and app.app_id:
                        seen.setdefault(app.name.casefold(), app)
                self._catalog = sorted(seen.values(), key=lambda a: a.name.casefold())
                self._catalog_at = now
            return list(self._catalog)

    async def search(self, query: str | None, *, limit: int) -> list[App]:
        apps = await self.apps()
        if query:
            needle = query.casefold()
            apps = [a for a in apps if needle in a.name.casefold()]
        return apps[:limit]

    async def find(self, name: str) -> App:
        apps = await self.apps()
        wanted = name.strip().casefold()
        for app in apps:
            if app.name.casefold() == wanted:
                return app
        names = [a.name for a in apps]
        close = difflib.get_close_matches(name, names, n=5, cutoff=0.5)
        hint = f" Parecidos: {', '.join(close)}." if close else ""
        raise InputValidationError(f"programa não encontrado: {name!r}",
                                   public_message=f"Programa '{name}' não encontrado no "
                                   f"Menu Iniciar.{hint}")

    async def launch(self, app: App) -> None:
        self._require_supported()
        await asyncio.to_thread(self.backend.launch_app, app.app_id)
        log.info("app_launched", app=app.name)

    # ------------------------------------------------------------------ Lixeira
    async def can_recycle(self, path: Path) -> bool:
        self._require_supported()
        return await asyncio.to_thread(self.backend.recycle_bin_available, path)

    async def recycle(self, path: Path) -> None:
        self._require_supported()
        await asyncio.to_thread(self.backend.move_to_recycle_bin, path)

    # ------------------------------------------------------------------ energia
    async def shutdown(self, *, restart: bool) -> PendingShutdown:
        self._require_supported()
        verb = "reiniciar" if restart else "desligar"
        message = (f"O Rafael vai {verb} o computador em {self.shutdown_delay_seconds} s, "
                   "a seu pedido. Para cancelar, use o painel do Rafael.")
        await asyncio.to_thread(self.backend.schedule_shutdown, restart=restart,
                                delay_seconds=self.shutdown_delay_seconds, message=message)
        self.pending_shutdown = PendingShutdown(
            restart, self._clock.now() + timedelta(seconds=self.shutdown_delay_seconds))
        return self.pending_shutdown

    async def cancel_shutdown(self) -> bool:
        self._require_supported()
        cancelled = await asyncio.to_thread(self.backend.abort_shutdown)
        self.pending_shutdown = None
        return cancelled
