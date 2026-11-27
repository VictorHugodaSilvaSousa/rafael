"""Fila de aprovações. Só um humano autenticado, com CSRF válido, aprova ou rejeita.

Aprovar executa imediatamente a ação, com os argumentos armazenados (o que foi mostrado).
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Path
from pydantic import BaseModel, ConfigDict, Field

from rafael.api.auth import CsrfPrincipal, Ctx, Principal
from rafael.tools.approvals import ApprovalRequest
from rafael.tools.executor import ExecutionOutcome

router = APIRouter(prefix="/api/approvals", tags=["approvals"])

ApprovalId = Annotated[str, Path(pattern=r"^apr_[0-9a-f]{32}$")]


def _view(request: ApprovalRequest) -> dict[str, Any]:
    return {
        "id": request.id,
        "session_id": request.session_id,
        "tool": request.tool_name,
        "tool_version": request.tool_version,
        "effect_class": request.effect_class,
        "summary": request.summary,
        "arguments": request.arguments,
        "payload_hash": request.payload_hash,
        "status": request.status.value,
        "model_claimed_approval": request.model_claimed_approval,
        "tainted": request.tainted,
        "created_at": request.created_at.isoformat(),
        "expires_at": request.expires_at.isoformat(),
        "decided_by": request.decided_by,
        "execution_status": request.execution_status,
    }


@router.get("")
async def list_pending(ctx: Ctx, principal: Principal) -> list[dict[str, Any]]:
    return [_view(r) for r in await ctx.approvals.list_pending(user_id=principal.user_id)]


@router.get("/{approval_id}")
async def get_approval(approval_id: ApprovalId, ctx: Ctx,
                       principal: Principal) -> dict[str, Any]:
    return _view(await ctx.approvals.get(approval_id, user_id=principal.user_id))


class ApproveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Obrigatório (= "CONFIRMAR") só para ações destrutivas; o serviço impõe isso.
    confirmation: str | None = Field(default=None, max_length=32)


@router.post("/{approval_id}/approve")
async def approve(approval_id: ApprovalId, ctx: Ctx, principal: CsrfPrincipal,
                  body: ApproveBody | None = None) -> dict[str, Any]:
    grant = await ctx.approvals.approve(
        approval_id, principal, confirmation=body.confirmation if body else None)
    outcome: ExecutionOutcome = await ctx.executor.execute_approved(grant, principal)
    ctx.events.publish("approval.decided", principal.user_id, {
        "approval_id": approval_id, "decision": "approved", "execution": outcome.status.value,
    })
    return {"approval_id": approval_id, "outcome": outcome.model_dump(mode="json")}


@router.post("/{approval_id}/reject")
async def reject(approval_id: ApprovalId, ctx: Ctx,
                 principal: CsrfPrincipal) -> dict[str, str]:
    await ctx.approvals.reject(approval_id, principal)
    ctx.events.publish("approval.decided", principal.user_id,
                       {"approval_id": approval_id, "decision": "rejected"})
    return {"approval_id": approval_id, "status": "rejected"}
