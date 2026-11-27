from __future__ import annotations

from datetime import timedelta

import pytest

from rafael.core.clock import FrozenClock
from rafael.core.errors import AuthenticationError, PermissionDeniedError
from rafael.security.sessions import LOCAL_USER_ID, HumanPrincipal, SessionService
from rafael.storage.database import Database


async def test_no_default_credentials(sessions: SessionService) -> None:
    assert not await sessions.is_initialized()
    for guess in ("admin", "admin:admin", "", "password", "rafael"):
        with pytest.raises(AuthenticationError):
            await sessions.login(guess)


async def test_login_flow_and_wrong_secret(sessions: SessionService) -> None:
    secret = await sessions.rotate_login_secret()
    assert len(secret) >= 40
    with pytest.raises(AuthenticationError):
        await sessions.login(secret + "x")
    result = await sessions.login(secret)
    principal = await sessions.authenticate(result.session_token)
    assert principal.user_id == LOCAL_USER_ID
    assert principal.session_id == result.session_id


async def test_only_hashes_are_stored(sessions: SessionService, db: Database) -> None:
    secret = await sessions.rotate_login_secret()
    result = await sessions.login(secret)
    dump = "\n".join(await db.run(lambda c: list(c.iterdump())))
    assert secret not in dump
    assert result.session_token not in dump
    assert result.csrf_token not in dump
    assert result.session_token not in repr(result)


async def test_unauthenticated_access_is_rejected(sessions: SessionService) -> None:
    for token in (None, "", "token-inventado"):
        with pytest.raises(AuthenticationError):
            await sessions.authenticate(token)


async def test_session_expires(sessions: SessionService, clock: FrozenClock) -> None:
    result = await sessions.login(await sessions.rotate_login_secret())
    clock.advance(timedelta(minutes=59))
    await sessions.authenticate(result.session_token)
    clock.advance(timedelta(minutes=2))
    with pytest.raises(AuthenticationError):
        await sessions.authenticate(result.session_token)


async def test_logout_revokes_only_that_session(sessions: SessionService) -> None:
    secret = await sessions.rotate_login_secret()
    a, b = await sessions.login(secret), await sessions.login(secret)
    await sessions.logout(await sessions.authenticate(a.session_token))
    with pytest.raises(AuthenticationError):
        await sessions.authenticate(a.session_token)
    await sessions.authenticate(b.session_token)


async def test_rotation_revokes_all_sessions_and_old_secret(sessions: SessionService) -> None:
    old = await sessions.rotate_login_secret()
    s = await sessions.login(old)
    new = await sessions.rotate_login_secret()
    with pytest.raises(AuthenticationError):
        await sessions.authenticate(s.session_token)
    with pytest.raises(AuthenticationError):
        await sessions.login(old)
    await sessions.login(new)


async def test_csrf_is_bound_to_session(sessions: SessionService) -> None:
    secret = await sessions.rotate_login_secret()
    a, b = await sessions.login(secret), await sessions.login(secret)
    pa = await sessions.authenticate(a.session_token)
    await sessions.verify_csrf(pa, a.csrf_token)
    for bad in (None, "", b.csrf_token, a.session_token):
        with pytest.raises(PermissionDeniedError):
            await sessions.verify_csrf(pa, bad)


def test_human_principal_cannot_be_forged() -> None:
    with pytest.raises(PermissionDeniedError):
        HumanPrincipal("local", "sess_fake")
    with pytest.raises(PermissionDeniedError):
        HumanPrincipal("local", "sess_fake", object())
