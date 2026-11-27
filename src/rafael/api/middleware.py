"""Middleware HTTP: correlation ID, rate limit, checagem de Origin, cabeçalhos de segurança,
log de acesso sem query string e métricas.

A checagem de Host (DNS rebinding) fica no ``TrustedHostMiddleware``, registrado em ``app.py``.
"""

from __future__ import annotations

import re
import time
from collections.abc import Awaitable, Callable

from fastapi import Request, Response
from fastapi.responses import JSONResponse

from rafael.api.errors import error_body
from rafael.core.errors import RateLimitedError
from rafael.core.logging import bind_context, get_logger, new_id

log = get_logger(__name__)

_REQUEST_ID = re.compile(r"^[A-Za-z0-9_-]{8,64}$")
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; "
    "media-src 'self' blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
    "form-action 'self'; "
    "frame-ancestors 'none'"
)


def _security_headers(response: Response, *, tls: bool, api: bool) -> None:
    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    response.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    # Microfone só para o próprio painel (voz); o navegador ainda pede permissão ao usuário.
    response.headers["Permissions-Policy"] = "camera=(), microphone=(self), geolocation=()"
    if api:
        response.headers["Cache-Control"] = "no-store"
    if tls:
        response.headers["Strict-Transport-Security"] = "max-age=31536000"


async def security_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    ctx = request.app.state.ctx
    incoming = request.headers.get("x-request-id", "")
    correlation_id = incoming if _REQUEST_ID.match(incoming) else new_id("req")
    path = request.url.path
    is_api = path.startswith("/api/")
    started = time.perf_counter()

    with bind_context(correlation_id=correlation_id):
        response: Response
        try:
            if is_api:
                client = request.client.host if request.client else "unknown"
                request.app.state.api_limiter.check(f"ip:{client}")
            origin = request.headers.get("origin")
            if (
                request.method not in _SAFE_METHODS
                and origin is not None
                and origin not in ctx.settings.allowed_origins
            ):
                log.warning("origin_rejected", method=request.method, path=path)
                response = JSONResponse(error_body("bad_origin", "Origem não permitida."),
                                        status_code=403)
            else:
                response = await call_next(request)
        except RateLimitedError as exc:
            response = JSONResponse(error_body(exc.code, exc.public_message), status_code=429)
            response.headers["Retry-After"] = "10"

        duration_ms = (time.perf_counter() - started) * 1000
        route = request.scope.get("route")
        route_path = getattr(route, "path", "unmatched")
        response.headers["X-Request-ID"] = correlation_id
        _security_headers(response, tls=ctx.settings.tls_enabled, api=is_api)
        ctx.metrics.observe(f"http {request.method} {route_path} {response.status_code}",
                            duration_ms)
        # Só o caminho do template de rota: nunca a query string (pode conter tokens).
        log.info("http_request", method=request.method, route=route_path,
                 status=response.status_code, duration_ms=round(duration_ms, 2))
        return response
