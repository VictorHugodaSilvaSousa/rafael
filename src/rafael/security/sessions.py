"""Autenticação local e sessões.

- Não existe credencial padrão. ``rafael init`` gera um segredo de login aleatório, mostra
  uma única vez e guarda apenas o hash. Sem ``init``, nenhum login é possível.
- O login cria uma sessão com token e token CSRF aleatórios (só os hashes vão ao banco),
  com expiração. Logout e revogação são imediatos. Rotacionar o segredo revoga todas as sessões.
- ``HumanPrincipal`` representa um humano autenticado. Ele só é emitido por
  ``SessionService.authenticate``. É o único tipo aceito para aprovar ações.
"""

from __future__ import annotations

import hmac
import sqlite3
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from rafael.config.secrets import generate_token, hash_token, verify_token
from rafael.core.clock import Clock, to_db
from rafael.core.errors import AuthenticationError, PermissionDeniedError
from rafael.storage.database import Database

LOCAL_USER_ID = "local"
_ISSUER = object()


@dataclass(frozen=True, slots=True)
class HumanPrincipal:
    user_id: str
    session_id: str
    _issuer: object = field(repr=False, compare=False, default=None)

    def __post_init__(self) -> None:
        if self._issuer is not _ISSUER:
            raise PermissionDeniedError("HumanPrincipal só pode ser emitido pelo SessionService")


@dataclass(frozen=True, slots=True)
class LoginResult:
    session_id: str
    session_token: str = field(repr=False)
    csrf_token: str = field(repr=False)
    expires_at: datetime


class SessionService:
    name = "sessions"

    def __init__(self, db: Database, clock: Clock, ttl: timedelta) -> None:
        self._db = db
        self._clock = clock
        self._ttl = ttl

    # ------------------------------------------------------------ credencial de login
    async def is_initialized(self) -> bool:
        row = await self._db.run(
            lambda c: c.execute("SELECT 1 FROM auth_credentials WHERE id='login'").fetchone()
        )
        return row is not None

    async def rotate_login_secret(self) -> str:
        """Gera um novo segredo de login e revoga todas as sessões, de forma atômica.

        Devolve o segredo em texto puro: o chamador deve mostrá-lo uma vez e descartá-lo.
        """
        secret = generate_token()
        now = to_db(self._clock.now())

        def write(conn: sqlite3.Connection) -> None:
            conn.execute(
                "INSERT INTO auth_credentials (id, secret_hash, created_at) VALUES ('login', ?, ?)"
                " ON CONFLICT(id) DO UPDATE SET secret_hash=excluded.secret_hash,"
                " created_at=excluded.created_at",
                (hash_token(secret), now),
            )
            conn.execute("UPDATE sessions SET revoked_at=? WHERE revoked_at IS NULL", (now,))

        await self._db.transaction(write)
        return secret

    # ------------------------------------------------------------ sessões
    async def login(self, secret: str) -> LoginResult:
        row = await self._db.run(
            lambda c: c.execute(
                "SELECT secret_hash FROM auth_credentials WHERE id='login'"
            ).fetchone()
        )
        # Mesma resposta para "não inicializado" e "segredo errado".
        if row is None or not verify_token(secret, row["secret_hash"]):
            raise AuthenticationError("login inválido", public_message="Credenciais inválidas.")

        session_id = f"sess_{uuid.uuid4().hex}"
        token, csrf = generate_token(), generate_token()
        now = self._clock.now()
        expires = now + self._ttl
        await self._db.transaction(
            lambda c: c.execute(
                "INSERT INTO sessions (id, user_id, token_hash, csrf_hash, created_at,"
                " expires_at, last_seen_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                (session_id, LOCAL_USER_ID, hash_token(token), hash_token(csrf),
                 to_db(now), to_db(expires), to_db(now)),
            )
        )
        return LoginResult(session_id, token, csrf, expires)

    async def authenticate(self, session_token: str | None) -> HumanPrincipal:
        if not session_token:
            raise AuthenticationError("token ausente")
        now = to_db(self._clock.now())
        token_hash = hash_token(session_token)

        def check(conn: sqlite3.Connection) -> sqlite3.Row | None:
            row: sqlite3.Row | None = conn.execute(
                "SELECT id, user_id FROM sessions WHERE token_hash=? AND revoked_at IS NULL"
                " AND expires_at > ?",
                (token_hash, now),
            ).fetchone()
            if row is not None:
                conn.execute("UPDATE sessions SET last_seen_at=? WHERE id=?", (now, row["id"]))
            return row

        row = await self._db.transaction(check)
        if row is None:
            raise AuthenticationError("sessão inválida, expirada ou revogada")
        return HumanPrincipal(row["user_id"], row["id"], _ISSUER)

    async def verify_csrf(self, principal: HumanPrincipal, csrf_token: str | None) -> None:
        row = await self._db.run(
            lambda c: c.execute(
                "SELECT csrf_hash FROM sessions WHERE id=?", (principal.session_id,)
            ).fetchone()
        )
        if (
            not csrf_token
            or row is None
            or not hmac.compare_digest(hash_token(csrf_token), row["csrf_hash"])
        ):
            raise PermissionDeniedError("CSRF inválido", public_message="Requisição recusada.")

    async def revoke(self, session_id: str) -> None:
        now = to_db(self._clock.now())
        await self._db.transaction(
            lambda c: c.execute(
                "UPDATE sessions SET revoked_at=? WHERE id=? AND revoked_at IS NULL",
                (now, session_id),
            )
        )

    async def logout(self, principal: HumanPrincipal) -> None:
        await self.revoke(principal.session_id)

    async def revoke_all(self) -> int:
        """Revoga todas as sessões ativas (ex.: suspeita de cookie vazado)."""
        now = to_db(self._clock.now())
        cursor = await self._db.transaction(
            lambda c: c.execute("UPDATE sessions SET revoked_at=? WHERE revoked_at IS NULL",
                                (now,))
        )
        return int(cursor.rowcount)

    @property
    def ttl(self) -> timedelta:
        return self._ttl
