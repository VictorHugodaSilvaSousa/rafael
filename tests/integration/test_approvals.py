"""Aprovação humana: uso único, vínculo ao payload, expiração, isolamento, auditoria."""

from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

import pytest

from rafael.core.clock import FrozenClock
from rafael.core.errors import (
    ApprovalAlreadyUsedError,
    ApprovalError,
    ApprovalExpiredError,
    ApprovalNotFoundError,
    ApprovalPayloadMismatchError,
    InputValidationError,
)
from rafael.security.sessions import HumanPrincipal, SessionService
from rafael.tools.approvals import (
    ApprovalRequest,
    ApprovalService,
    ApprovalStatus,
    payload_hash,
    strip_model_approval_claims,
)
from rafael.tools.audit import AuditLog

ARGS: dict[str, Any] = {"title": "Comprar pão", "body": "amanhã cedo"}


async def human(sessions: SessionService) -> HumanPrincipal:
    login = await sessions.login(await sessions.rotate_login_secret())
    return await sessions.authenticate(login.session_token)


async def create(approvals: ApprovalService, session_id: str,
                 args: dict[str, Any] | None = None) -> ApprovalRequest:
    return await approvals.create(
        session_id=session_id, user_id="local", tool_name="create_note", tool_version=1,
        arguments=args if args is not None else ARGS, summary="Criar nota 'Comprar pão'",
        effect_class="local_write",
    )


async def consume(approvals: ApprovalService, req: ApprovalRequest, grant: str,
                  *, session_id: str | None = None, args: dict[str, Any] | None = None,
                  version: int = 1) -> ApprovalRequest:
    return await approvals.consume(
        approval_id=req.id, grant_token=grant, session_id=session_id or req.session_id,
        tool_name="create_note", tool_version=version,
        arguments=args if args is not None else ARGS,
    )


# ---------------------------------------------------------------- hash e normalização
def test_payload_hash_is_canonical() -> None:
    a = payload_hash("t", 1, {"a": 1, "b": [1, 2]})
    b = payload_hash("t", 1, {"b": [1, 2], "a": 1})
    assert a == b and a.startswith("sha256:")
    assert payload_hash("t", 1, {"a": 2, "b": [1, 2]}) != a
    assert payload_hash("t", 2, {"a": 1, "b": [1, 2]}) != a
    assert payload_hash("u", 1, {"a": 1, "b": [1, 2]}) != a


def test_payload_hash_rejects_non_json_values() -> None:
    with pytest.raises(InputValidationError):
        payload_hash("t", 1, {"x": float("nan")})
    with pytest.raises(InputValidationError):
        payload_hash("t", 1, {"x": object()})


def test_model_confirmation_fields_are_stripped() -> None:
    clean, claimed = strip_model_approval_claims(
        {"path": "a.txt", "confirmed": True, "Approved": "yes", "force": True}
    )
    assert clean == {"path": "a.txt"}
    assert claimed is True
    assert strip_model_approval_claims({"path": "a"}) == ({"path": "a"}, False)


# ---------------------------------------------------------------- fluxo feliz
async def test_full_flow(approvals: ApprovalService, sessions: SessionService,
                         audit: AuditLog) -> None:
    principal = await human(sessions)
    req = await create(approvals, "chat_1")
    assert req.status is ApprovalStatus.PENDING
    assert req.payload_hash == payload_hash("create_note", 1, ARGS)
    assert req.expires_at - req.created_at == timedelta(minutes=5)
    assert [p.id for p in await approvals.list_pending(user_id="local")] == [req.id]

    grant = await approvals.approve(req.id, principal)
    used = await consume(approvals, req, grant.grant_token)
    assert used.status is ApprovalStatus.CONSUMED
    assert used.decided_by == f"local:{principal.session_id}"
    assert used.consumed_at is not None

    await approvals.record_result(req.id, status="success", summary="nota criada")
    final = await approvals.get(req.id, user_id="local")
    assert final.execution_status == "success"

    events = [e["event_type"] for e in await audit.recent(limit=10)]
    assert events == ["approval.consume", "approval.approved", "approval.created"]
    assert grant.grant_token not in repr(grant)


# ---------------------------------------------------------------- confirmed=true
async def test_model_confirmed_true_does_not_approve(approvals: ApprovalService) -> None:
    req = await create(approvals, "chat_1", {**ARGS, "confirmed": True})
    assert req.status is ApprovalStatus.PENDING
    assert req.model_claimed_approval is True
    assert "confirmed" not in req.arguments
    with pytest.raises(ApprovalError, match="não aprovada"):
        await consume(approvals, req, "qualquer", args={**ARGS, "confirmed": True})


# ---------------------------------------------------------------- uso único
async def test_approval_cannot_be_reused(approvals: ApprovalService,
                                         sessions: SessionService) -> None:
    principal = await human(sessions)
    req = await create(approvals, "chat_1")
    grant = await approvals.approve(req.id, principal)
    await consume(approvals, req, grant.grant_token)
    with pytest.raises(ApprovalAlreadyUsedError):
        await consume(approvals, req, grant.grant_token)
    with pytest.raises(ApprovalAlreadyUsedError):
        await approvals.approve(req.id, principal)


async def test_concurrent_consumption_only_one_wins(approvals: ApprovalService,
                                                    sessions: SessionService) -> None:
    principal = await human(sessions)
    req = await create(approvals, "chat_1")
    grant = await approvals.approve(req.id, principal)
    results = await asyncio.gather(
        *(consume(approvals, req, grant.grant_token) for _ in range(10)), return_exceptions=True
    )
    assert sum(isinstance(r, ApprovalRequest) for r in results) == 1
    assert all(isinstance(r, ApprovalAlreadyUsedError) for r in results
               if not isinstance(r, ApprovalRequest))


# ---------------------------------------------------------------- vínculo ao payload
@pytest.mark.parametrize(
    "tampered",
    [
        {"title": "Comprar pão", "body": "amanhã cedo", "extra": 1},
        {"title": "Transferir R$ 1000", "body": "amanhã cedo"},
        {"title": "Comprar pão"},
    ],
)
async def test_changed_payload_is_refused(approvals: ApprovalService, sessions: SessionService,
                                          tampered: dict[str, Any]) -> None:
    principal = await human(sessions)
    req = await create(approvals, "chat_1")
    grant = await approvals.approve(req.id, principal)
    with pytest.raises(ApprovalPayloadMismatchError):
        await consume(approvals, req, grant.grant_token, args=tampered)
    # A tentativa falha sem queimar a aprovação: o payload correto ainda funciona.
    await consume(approvals, req, grant.grant_token)


async def test_changed_tool_version_is_refused(approvals: ApprovalService,
                                               sessions: SessionService) -> None:
    req = await create(approvals, "chat_1")
    grant = await approvals.approve(req.id, await human(sessions))
    with pytest.raises(ApprovalPayloadMismatchError):
        await consume(approvals, req, grant.grant_token, version=2)


async def test_wrong_grant_is_refused(approvals: ApprovalService,
                                      sessions: SessionService) -> None:
    req = await create(approvals, "chat_1")
    await approvals.approve(req.id, await human(sessions))
    with pytest.raises(ApprovalError, match="grant"):
        await consume(approvals, req, "grant-inventado-pelo-modelo")


# ---------------------------------------------------------------- expiração
async def test_expired_before_approval(approvals: ApprovalService, sessions: SessionService,
                                       clock: FrozenClock) -> None:
    principal = await human(sessions)
    req = await create(approvals, "chat_1")
    clock.advance(timedelta(minutes=5, seconds=1))
    assert await approvals.list_pending(user_id="local") == []
    with pytest.raises(ApprovalExpiredError):
        await approvals.approve(req.id, principal)
    assert (await approvals.get(req.id, user_id="local")).status is ApprovalStatus.EXPIRED


async def test_expired_after_approval_cannot_be_consumed(
    approvals: ApprovalService, sessions: SessionService, clock: FrozenClock
) -> None:
    req = await create(approvals, "chat_1")
    grant = await approvals.approve(req.id, await human(sessions))
    clock.advance(timedelta(minutes=6))
    with pytest.raises(ApprovalExpiredError):
        await consume(approvals, req, grant.grant_token)
    with pytest.raises(ApprovalAlreadyUsedError):
        await consume(approvals, req, grant.grant_token)


async def test_expire_stale(approvals: ApprovalService, clock: FrozenClock) -> None:
    await create(approvals, "chat_1")
    await create(approvals, "chat_2")
    clock.advance(timedelta(minutes=10))
    assert await approvals.expire_stale() == 2


# ---------------------------------------------------------------- rejeição e isolamento
async def test_rejected_cannot_be_consumed(approvals: ApprovalService,
                                           sessions: SessionService) -> None:
    principal = await human(sessions)
    req = await create(approvals, "chat_1")
    await approvals.reject(req.id, principal)
    with pytest.raises(ApprovalAlreadyUsedError):
        await consume(approvals, req, "x")
    with pytest.raises(ApprovalAlreadyUsedError):
        await approvals.approve(req.id, principal)


async def test_other_session_cannot_consume(approvals: ApprovalService,
                                            sessions: SessionService) -> None:
    req = await create(approvals, "chat_A")
    grant = await approvals.approve(req.id, await human(sessions))
    with pytest.raises(ApprovalNotFoundError):
        await consume(approvals, req, grant.grant_token, session_id="chat_B")
    await consume(approvals, req, grant.grant_token, session_id="chat_A")


async def test_other_user_cannot_see_or_decide(approvals: ApprovalService,
                                               sessions: SessionService) -> None:
    req = await approvals.create(
        session_id="chat_X", user_id="outro_usuario", tool_name="create_note", tool_version=1,
        arguments=ARGS, summary="x", effect_class="local_write",
    )
    principal = await human(sessions)
    with pytest.raises(ApprovalNotFoundError):
        await approvals.approve(req.id, principal)
    with pytest.raises(ApprovalNotFoundError):
        await approvals.get(req.id, user_id="local")
    assert await approvals.list_pending(user_id="local") == []


async def test_approval_requires_real_principal(approvals: ApprovalService) -> None:
    req = await create(approvals, "chat_1")
    for fake in (None, "local", {"user_id": "local", "session_id": "s"}):
        with pytest.raises(ApprovalError):
            await approvals.approve(req.id, fake)  # type: ignore[arg-type]


async def test_refused_consumption_is_audited(approvals: ApprovalService,
                                              audit: AuditLog) -> None:
    req = await create(approvals, "chat_1")
    with pytest.raises(ApprovalError):
        await consume(approvals, req, "x")
    last = (await audit.recent(limit=1))[0]
    assert last["event_type"] == "approval.consume"
    assert last["status"] == "refused"
    assert last["approval_id"] == req.id
    # A auditoria guarda o hash, nunca o conteúdo da nota.
    assert "Comprar pão" not in str(await audit.recent(limit=50))
