"""Tradução de erros para respostas HTTP. Nunca devolve stack trace nem valores de entrada."""

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException

from rafael.core import errors
from rafael.core.logging import correlation_id_var, get_logger

log = get_logger(__name__)

_STATUS: tuple[tuple[type[errors.RafaelError], int], ...] = (
    (errors.AuthenticationError, 401),
    (errors.RateLimitedError, 429),
    (errors.NotFoundError, 404),
    (errors.PermissionDeniedError, 403),
    (errors.InputValidationError, 422),
    (errors.ToolTimeoutError, 504),
    (errors.ExternalServiceError, 502),
    (errors.ConfigError, 500),
)

_ERROR_PAGE = """<!doctype html>
<html lang="pt-BR"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Rafael: {title}</title><link rel="stylesheet" href="/static/style.css"></head>
<body><main class="error-page"><h1>{title}</h1><p>{message}</p>
<p><a href="/">Voltar ao painel</a></p></main></body></html>"""


def status_for(exc: errors.RafaelError) -> int:
    for cls, status in _STATUS:
        if isinstance(exc, cls):
            return status
    return 500


def error_body(code: str, message: str) -> dict[str, object]:
    return {"error": {"code": code, "message": message}, "correlation_id": correlation_id_var.get()}


def _is_api(request: Request) -> bool:
    return request.url.path.startswith("/api/") or request.url.path in ("/health", "/ready")


def install_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(errors.RafaelError)
    async def rafael_error(request: Request, exc: errors.RafaelError) -> Response:
        status = status_for(exc)
        if status >= 500:
            log.error("request_failed", error_code=exc.code, detail=exc.detail)
        return JSONResponse(error_body(exc.code, exc.public_message), status_code=status)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> Response:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in err.get('loc', ()) if p != 'body') or 'body'}: "
            f"{err.get('msg', 'inválido')}"
            for err in exc.errors()
        )
        return JSONResponse(error_body("validation_error", f"Parâmetros inválidos: {problems}"),
                            status_code=422)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> Response:
        message = "Página não encontrada." if exc.status_code == 404 else "Requisição recusada."
        if _is_api(request):
            return JSONResponse(error_body(f"http_{exc.status_code}", message),
                                status_code=exc.status_code)
        page = _ERROR_PAGE.format(title=f"Erro {exc.status_code}", message=message)
        return HTMLResponse(page, status_code=exc.status_code)

    @app.exception_handler(Exception)
    async def unexpected(request: Request, exc: Exception) -> Response:
        log.error("unhandled_exception", error_type=type(exc).__name__, exc_info=exc)
        message = "Ocorreu um erro interno. Use o correlation_id para investigar nos logs."
        if _is_api(request):
            return JSONResponse(error_body("internal_error", message), status_code=500)
        page = _ERROR_PAGE.format(title="Algo deu errado", message=message)
        return HTMLResponse(page, status_code=500)
