"""Estado das ações sensíveis e controles diretos do humano (sem passar pelo modelo)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from rafael.api.auth import CsrfPrincipal, Ctx, Principal
from rafael.core.errors import InputValidationError
from rafael.tools.audit import AuditEvent

router = APIRouter(prefix="/api/system", tags=["system"])


@router.get("")
async def system_state(ctx: Ctx, principal: Principal) -> dict[str, Any]:
    system = ctx.services.system
    messaging = ctx.services.messaging
    pending = system.pending_shutdown if system else None
    return {
        "sensitive_actions_enabled": ctx.settings.sensitive_actions_enabled,
        "platform_supported": bool(system and system.supported),
        "shutdown_delay_seconds": ctx.settings.shutdown_delay_seconds,
        "pending_shutdown": None if pending is None else {
            "restart": pending.restart, "at": pending.at.isoformat()},
        "message_channels": messaging.channels() if messaging else {},
        "messages_per_hour": ctx.settings.messages_per_hour,
    }


@router.post("/cancel-shutdown")
async def cancel_shutdown(ctx: Ctx, principal: CsrfPrincipal) -> dict[str, bool]:
    """Botão do painel: o humano cancela direto, sem aprovação (cancelar é sempre seguro)."""
    if ctx.services.system is None:
        raise InputValidationError("ações desligadas",
                                   public_message="Ações do sistema estão desligadas.")
    cancelled = await ctx.services.system.cancel_shutdown()
    await ctx.audit.record(AuditEvent(
        event_type="system.cancel_shutdown", status="success" if cancelled else "noop",
        user_id=principal.user_id, session_id=principal.session_id))
    return {"cancelled": cancelled}
