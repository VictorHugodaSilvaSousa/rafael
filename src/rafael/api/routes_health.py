"""``/health`` (o processo responde) e ``/ready`` (banco e tarefas ok). Sem autenticação e
sem detalhes internos além do necessário para diagnóstico local."""

from __future__ import annotations

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from rafael.api.auth import Ctx
from rafael.core.errors import RafaelError
from rafael.storage.migrations import bundled_migrations, current_version

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
async def ready(ctx: Ctx) -> JSONResponse:
    checks: dict[str, bool] = {}
    try:
        checks["database"] = await ctx.db.run(
            lambda c: c.execute("SELECT 1").fetchone()[0] == 1
        )
        checks["migrations"] = await current_version(ctx.db) == len(bundled_migrations())
    except RafaelError:
        checks.setdefault("database", False)
        checks.setdefault("migrations", False)
    checks["background_tasks"] = not ctx.supervisor.failures
    ok = all(checks.values())
    return JSONResponse({"status": "ready" if ok else "not_ready", "checks": checks},
                        status_code=200 if ok else 503)
