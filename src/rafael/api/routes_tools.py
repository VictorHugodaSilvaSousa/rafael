"""Leitura do estado: status, ferramentas, auditoria e métricas (todas autenticadas)."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Query

from rafael import __version__
from rafael.api.auth import Ctx, Principal
from rafael.tools.executor import Caller
from rafael.tools.permissions import CallContext

router = APIRouter(prefix="/api", tags=["state"])


@router.get("/status")
async def status(ctx: Ctx, principal: Principal) -> dict[str, Any]:
    s = ctx.settings
    pending = await ctx.approvals.list_pending(user_id=principal.user_id)
    return {
        "version": __version__,
        "env": s.env,
        "permission_profile": s.permission_profile.value,
        "llm_provider": s.llm_provider,
        "llm_model": s.effective_llm_model,
        "llm_base_url": s.effective_llm_base_url,
        "llm_fallback": s.llm_fallback,
        "llm_last_used": ctx.llm.last_provider,
        "tls": s.tls_enabled,
        "lan": s.allow_lan,
        "tools": len(ctx.registry),
        "file_roots": sorted(s.file_roots),
        "pending_approvals": len(pending),
        "event_subscribers": ctx.events.subscriber_count(principal.user_id),
        "background_task_failures": [f.task_name for f in ctx.supervisor.failures],
        "memory": (await ctx.memory.get_settings(principal.user_id)).model_dump(),
        "chat_retention_days": s.chat_retention_days,
    }


@router.get("/tools")
async def tools(ctx: Ctx, principal: Principal) -> list[dict[str, Any]]:
    caller = Caller.from_principal(principal)
    call_ctx = CallContext(caller.session_id, True, caller.granted_permissions)
    result = []
    for spec in ctx.registry.specs():
        decision = ctx.policy.decide(spec, call_ctx)
        result.append({
            "name": spec.name,
            "description": spec.description,
            "effect_class": spec.effect_class,
            "permissions": sorted(spec.permissions),
            "timeout_seconds": spec.timeout_seconds,
            "max_concurrency": spec.max_concurrency,
            "enabled": spec.enabled,
            "policy": decision.decision.value,
            "policy_reason": decision.reason,
            "input_schema": spec.input_schema,
        })
    return result


@router.get("/audit")
async def audit(
    ctx: Ctx,
    principal: Principal,
    limit: Annotated[int, Query(ge=1, le=500)] = 100,
    session_id: Annotated[str | None, Query(max_length=64)] = None,
) -> list[dict[str, Any]]:
    return await ctx.audit.recent(limit=limit, session_id=session_id,
                                  user_id=principal.user_id)


@router.get("/metrics")
async def metrics(ctx: Ctx, principal: Principal) -> dict[str, Any]:
    return ctx.metrics.snapshot()
