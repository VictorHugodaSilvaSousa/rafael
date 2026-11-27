"""Login, logout, revogação e dependências de autenticação.

- Sessão em cookie ``rafael_session``: HttpOnly, SameSite=Strict, Secure quando há TLS.
- CSRF double-submit **vinculado à sessão**: o cookie ``rafael_csrf`` (legível pelo JS) é
  reenviado no cabeçalho ``X-CSRF-Token`` e conferido contra o hash da sessão no banco.
- Nenhum token em query string ou ``localStorage``.
- Login tem rate limit próprio, mais restrito.
"""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from rafael.bootstrap import AppContext
from rafael.core.logging import session_id_var
from rafael.security.sessions import HumanPrincipal

SESSION_COOKIE = "rafael_session"
CSRF_COOKIE = "rafael_csrf"
CSRF_HEADER = "x-csrf-token"


def get_ctx(request: Request) -> AppContext:
    ctx: AppContext = request.app.state.ctx
    return ctx


Ctx = Annotated[AppContext, Depends(get_ctx)]


async def current_principal(request: Request, ctx: Ctx) -> HumanPrincipal:
    principal = await ctx.sessions.authenticate(request.cookies.get(SESSION_COOKIE))
    session_id_var.set(principal.session_id)
    return principal


async def csrf_principal(
    request: Request, ctx: Ctx, principal: Annotated[HumanPrincipal, Depends(current_principal)]
) -> HumanPrincipal:
    await ctx.sessions.verify_csrf(principal, request.headers.get(CSRF_HEADER))
    return principal


Principal = Annotated[HumanPrincipal, Depends(current_principal)]
CsrfPrincipal = Annotated[HumanPrincipal, Depends(csrf_principal)]

router = APIRouter(prefix="/api/auth", tags=["auth"])


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    secret: SecretStr = Field(min_length=1, max_length=256)


def _set_cookies(response: Response, ctx: AppContext, session_token: str, csrf: str) -> None:
    max_age = int(ctx.sessions.ttl.total_seconds())
    secure = ctx.settings.tls_enabled
    response.set_cookie(SESSION_COOKIE, session_token, max_age=max_age, httponly=True,
                        secure=secure, samesite="strict", path="/")
    response.set_cookie(CSRF_COOKIE, csrf, max_age=max_age, httponly=False,
                        secure=secure, samesite="strict", path="/")


def _clear_cookies(response: Response) -> None:
    for name in (SESSION_COOKIE, CSRF_COOKIE):
        response.delete_cookie(name, path="/", samesite="strict")


@router.post("/login")
async def login(body: LoginRequest, request: Request, response: Response,
                ctx: Ctx) -> dict[str, Any]:
    client = request.client.host if request.client else "unknown"
    request.app.state.login_limiter.check(f"login:{client}")
    result = await ctx.sessions.login(body.secret.get_secret_value())
    _set_cookies(response, ctx, result.session_token, result.csrf_token)
    return {"session_id": result.session_id, "expires_at": result.expires_at.isoformat()}


@router.post("/logout", status_code=204)
async def logout(response: Response, ctx: Ctx, principal: CsrfPrincipal) -> Response:
    await ctx.sessions.logout(principal)
    response.status_code = 204
    _clear_cookies(response)
    return response


@router.post("/revoke-all")
async def revoke_all(response: Response, ctx: Ctx, principal: CsrfPrincipal) -> dict[str, int]:
    revoked = await ctx.sessions.revoke_all()
    _clear_cookies(response)
    return {"revoked_sessions": revoked}


@router.get("/me")
async def me(principal: Principal) -> dict[str, str]:
    return {"user_id": principal.user_id, "session_id": principal.session_id}
