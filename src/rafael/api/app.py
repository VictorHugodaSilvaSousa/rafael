"""Montagem da aplicação FastAPI.

O ciclo de vida da aplicação (lifespan) é o ``Lifecycle`` do ``AppContext``: banco,
migrações, supervisor e agendador iniciam com o servidor e param com ele, em ordem.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.trustedhost import TrustedHostMiddleware

from rafael import __version__
from rafael.api import (
    auth,
    routes_approval,
    routes_chat,
    routes_health,
    routes_memory,
    routes_system,
    routes_tools,
    routes_voice,
    voice_ws,
    websocket,
)
from rafael.api.errors import install_error_handlers
from rafael.api.middleware import security_middleware
from rafael.bootstrap import AppContext
from rafael.security.ratelimit import RateLimiter

DASHBOARD_DIR = Path(__file__).resolve().parent.parent / "dashboard"


def create_app(ctx: AppContext, *, ws_heartbeat_seconds: float = 25.0) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        async with ctx.lifecycle:
            yield

    # Sem /docs nem /openapi.json: menos superfície, e a CSP não precisaria de exceções.
    app = FastAPI(title="Rafael", version=__version__, lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    settings = ctx.settings
    app.state.ctx = ctx
    app.state.ws_heartbeat_seconds = ws_heartbeat_seconds
    app.state.api_limiter = RateLimiter(
        capacity=settings.rate_limit_per_minute,
        refill_per_second=settings.rate_limit_per_minute / 60,
    )
    app.state.voice_limiter = RateLimiter(capacity=20, refill_per_second=20 / 60)
    app.state.login_limiter = RateLimiter(
        capacity=settings.login_attempts_per_minute,
        refill_per_second=settings.login_attempts_per_minute / 60,
    )

    install_error_handlers(app)
    app.middleware("http")(security_middleware)
    # Adicionado por último = camada mais externa: Host inválido nem chega às rotas.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.allowed_hosts)

    for router in (routes_health.router, auth.router, routes_chat.router,
                   routes_approval.router, routes_tools.router, routes_memory.router,
                   routes_system.router, routes_voice.router, websocket.router,
                   voice_ws.router):
        app.include_router(router)

    app.mount("/static", StaticFiles(directory=DASHBOARD_DIR / "static"), name="static")

    @app.get("/", include_in_schema=False)
    async def index() -> FileResponse:
        return FileResponse(DASHBOARD_DIR / "static" / "index.html")

    return app
