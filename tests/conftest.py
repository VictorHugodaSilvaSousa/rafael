"""Fixtures compartilhadas.

``_forbid_process_execution`` (autouse) faz qualquer tentativa de criar processo falhar
durante todos os testes. É uma garantia de comportamento: se algum caminho de código do
Rafael tentar executar um comando, o teste quebra.
"""

from __future__ import annotations

import asyncio
import os
import subprocess
from collections.abc import AsyncIterator, Callable, Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from api_support import ApiEnv, make_api_env
from rafael.config.profiles import PermissionProfile
from rafael.config.settings import Settings, load_settings
from rafael.core.clock import FrozenClock
from rafael.security.paths import PathGuard
from rafael.security.redaction import Redactor
from rafael.security.sessions import HumanPrincipal, SessionService
from rafael.storage.database import Database
from rafael.storage.migrations import migrate
from rafael.tools.approvals import ApprovalService
from rafael.tools.audit import AuditLog
from rafael.tools.executor import Caller, ToolExecutor
from rafael.tools.permissions import PermissionPolicy
from rafael.tools.registry import RuntimeInfo, ToolRegistry


class ProcessExecutionAttempted(AssertionError):
    pass


def _forbidden(*args: Any, **kwargs: Any) -> Any:
    raise ProcessExecutionAttempted(f"tentativa de criar processo: args={args!r}")


async def _forbidden_async(*args: Any, **kwargs: Any) -> Any:
    _forbidden(*args, **kwargs)


@pytest.fixture(autouse=True)
def _forbid_process_execution(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(subprocess, "Popen", _forbidden)
    monkeypatch.setattr(os, "system", _forbidden)
    monkeypatch.setattr(os, "popen", _forbidden)
    if hasattr(os, "startfile"):
        monkeypatch.setattr(os, "startfile", _forbidden)
    for name in ("execv", "execve", "execvp", "spawnv", "spawnve", "posix_spawn"):
        if hasattr(os, name):
            monkeypatch.setattr(os, name, _forbidden)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", _forbidden_async)
    monkeypatch.setattr(asyncio, "create_subprocess_shell", _forbidden_async)
    yield


@pytest.fixture(autouse=True)
def _isolated_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Nenhum teste lê o .env nem variáveis RAFAEL_* reais da máquina."""
    for key in list(os.environ):
        if key.startswith("RAFAEL_"):
            monkeypatch.delenv(key)
    # Nunca carregar o modelo de fala real nos testes (lento e baixa da internet).
    monkeypatch.setenv("RAFAEL_STT_PRELOAD", "false")
    monkeypatch.chdir(tmp_path)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return load_settings(_env_file=None, data_dir=tmp_path / "data", env="test")


@pytest.fixture
def clock() -> FrozenClock:
    return FrozenClock()


@pytest.fixture
async def db(tmp_path: Path) -> AsyncIterator[Database]:
    database = Database(tmp_path / "data" / "test.db")
    await database.start()
    await migrate(database)
    try:
        yield database
    finally:
        await database.stop()


@pytest.fixture
def redactor() -> Redactor:
    return Redactor()


@pytest.fixture
def audit(db: Database, clock: FrozenClock, redactor: Redactor) -> AuditLog:
    return AuditLog(db, clock, redactor)


@pytest.fixture
def approvals(db: Database, clock: FrozenClock, audit: AuditLog) -> ApprovalService:
    return ApprovalService(db, clock, audit, timedelta(minutes=5))


@pytest.fixture
def sessions(db: Database, clock: FrozenClock) -> SessionService:
    return SessionService(db, clock, timedelta(minutes=60))


ExecutorFactory = Callable[..., ToolExecutor]


@pytest.fixture
def make_executor(
    db: Database, clock: FrozenClock, approvals: ApprovalService, audit: AuditLog, tmp_path: Path
) -> ExecutorFactory:
    def factory(
        registry: ToolRegistry,
        *,
        profile: PermissionProfile = PermissionProfile.STRICT,
        paths: PathGuard | None = None,
    ) -> ToolExecutor:
        return ToolExecutor(
            registry=registry, policy=PermissionPolicy(profile), approvals=approvals,
            audit=audit, db=db, clock=clock,
            runtime=RuntimeInfo("0.0.test", clock.now(), tmp_path), paths=paths,
        )

    return factory


@pytest.fixture
async def principal(sessions: SessionService) -> HumanPrincipal:
    login = await sessions.login(await sessions.rotate_login_secret())
    return await sessions.authenticate(login.session_token)


@pytest.fixture
def caller(principal: HumanPrincipal) -> Caller:
    return Caller.from_principal(principal, session_id="chat_1")


# ------------------------------------------------------------------ API (TestClient)
@pytest.fixture
def api(tmp_path: Path) -> Iterator[ApiEnv]:
    yield from make_api_env(tmp_path)


@pytest.fixture
def logged(api: ApiEnv) -> ApiEnv:
    api.login()
    return api
