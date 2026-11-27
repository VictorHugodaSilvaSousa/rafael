"""Acesso ao SQLite.

Uma única conexão vive numa única thread de trabalho (``ThreadPoolExecutor`` com 1 worker,
não-daemon, encerrada no ``stop``). Isso serializa as escritas sem locks manuais e mantém o
event loop livre. ``check_same_thread`` permanece ligado como rede de segurança.

``transaction`` usa ``BEGIN IMMEDIATE``: ou tudo é gravado, ou nada (rollback em qualquer
exceção, que é relançada).
"""

from __future__ import annotations

import asyncio
import sqlite3
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path
from typing import Protocol, TypeVar

from rafael.core.errors import PermissionDeniedError, StorageError
from rafael.core.logging import get_logger
from rafael.storage.fs import ensure_private_dir, restrict_file

log = get_logger(__name__)

T = TypeVar("T")


class Database:
    name = "database"

    def __init__(self, path: Path) -> None:
        self._path = path
        self._executor: ThreadPoolExecutor | None = None
        self._conn: sqlite3.Connection | None = None

    @property
    def path(self) -> Path:
        return self._path

    async def start(self) -> None:
        if self._executor is not None:
            raise RuntimeError("database já iniciado")
        ensure_private_dir(self._path.parent)
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="rafael-db")
        try:
            await self._submit(self._open)
        except BaseException:
            self._executor.shutdown(wait=True)
            self._executor = None
            raise
        restrict_file(self._path)

    def _open(self) -> None:
        conn = sqlite3.connect(self._path, isolation_level=None, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=FULL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")
        self._conn = conn

    async def stop(self) -> None:
        if self._executor is None:
            return
        try:
            await self._submit(self._close)
        finally:
            self._executor.shutdown(wait=True)
            self._executor = None

    def _close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    async def _submit(self, fn: Callable[[], T]) -> T:
        if self._executor is None:
            raise StorageError("database não iniciado")
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(self._executor, fn)

    def _connection(self) -> sqlite3.Connection:
        if self._conn is None:
            raise StorageError("conexão indisponível")
        return self._conn

    async def run(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        """Executa ``fn`` na thread do banco, sem transação explícita (leituras)."""
        return await self._submit(lambda: fn(self._connection()))

    async def transaction(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        """Executa ``fn`` dentro de ``BEGIN IMMEDIATE``…``COMMIT`` (rollback em erro)."""
        return await self._submit(partial(self._in_transaction, fn))

    def _in_transaction(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        conn = self._connection()
        conn.execute("BEGIN IMMEDIATE")
        try:
            result = fn(conn)
        except BaseException:
            conn.execute("ROLLBACK")
            raise
        conn.execute("COMMIT")
        return result

    async def run_query_only(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        """Executa ``fn`` com ``PRAGMA query_only=ON``: qualquer escrita falha no SQLite."""
        return await self._submit(partial(self._in_query_only, fn))

    def _in_query_only(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        conn = self._connection()
        conn.execute("PRAGMA query_only=ON")
        try:
            return fn(conn)
        finally:
            conn.execute("PRAGMA query_only=OFF")


class DatabaseAccess(Protocol):
    """O que repositórios usam. Ferramentas recebem uma das duas implementações abaixo."""

    async def run(self, fn: Callable[[sqlite3.Connection], T]) -> T: ...

    async def transaction(self, fn: Callable[[sqlite3.Connection], T]) -> T: ...


class ReadOnlyDatabase:
    """Visão do banco entregue a ferramentas ``read_only``.

    Leituras rodam com ``query_only``; ``transaction`` é recusada. Assim, uma ferramenta
    declarada como somente leitura não consegue alterar estado, nem por bug.
    """

    def __init__(self, db: Database) -> None:
        self._db = db

    async def run(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        return await self._db.run_query_only(fn)

    async def transaction(self, fn: Callable[[sqlite3.Connection], T]) -> T:
        raise PermissionDeniedError("ferramenta read_only tentou abrir transação de escrita")
