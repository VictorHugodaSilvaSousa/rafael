"""Fronteiras HTTP/WS: autenticação, CSRF, Origin, Host, rate limit, sessões e vazamentos."""

from __future__ import annotations

import io
import logging
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from starlette.testclient import WebSocketDenialResponse
from starlette.websockets import WebSocketDisconnect

from api_support import ORIGIN, WS_URL, ApiEnv, make_api_env
from rafael.core.logging import configure_logging

PROTECTED_GET = ["/api/auth/me", "/api/approvals", "/api/tools", "/api/audit", "/api/status",
                 "/api/metrics", "/api/approvals/apr_" + "0" * 32]
PROTECTED_POST = ["/api/chat", "/api/auth/logout", "/api/auth/revoke-all",
                  "/api/approvals/apr_" + "0" * 32 + "/approve",
                  "/api/approvals/apr_" + "0" * 32 + "/reject"]


@pytest.mark.parametrize("path", PROTECTED_GET)
def test_get_requires_session(api: ApiEnv, path: str) -> None:
    response = api.client.get(path)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthenticated"


@pytest.mark.parametrize("path", PROTECTED_POST)
def test_post_requires_session(api: ApiEnv, path: str) -> None:
    response = api.client.post(path, json={"message": "x"}, headers={"origin": ORIGIN})
    assert response.status_code == 401


def test_token_in_query_string_is_not_accepted(logged: ApiEnv) -> None:
    token = logged.client.cookies.get("rafael_session")
    logged.client.cookies.clear()
    assert logged.client.get(f"/api/auth/me?session={token}").status_code == 401
    assert logged.client.get(
        "/api/auth/me", headers={"authorization": f"Bearer {token}"}).status_code == 401


# ---------------------------------------------------------------- CSRF e Origin
@pytest.mark.parametrize("header", [None, "", "inventado"])
def test_state_change_requires_matching_csrf(logged: ApiEnv, header: str | None) -> None:
    headers = {"origin": ORIGIN}
    if header is not None:
        headers["x-csrf-token"] = header
    response = logged.client.post("/api/chat", json={"message": "status"}, headers=headers)
    assert response.status_code == 403


def test_csrf_from_another_session_is_refused(tmp_path: Path) -> None:
    env_iter = make_api_env(tmp_path)
    env = next(env_iter)
    try:
        env.login()
        first_csrf = env.client.cookies.get("rafael_csrf")
        env.client.cookies.clear()
        env.client.post("/api/auth/login",
                        json={"secret": env.call(env.ctx.sessions.rotate_login_secret)},
                        headers={"origin": ORIGIN})
        response = env.client.post("/api/chat", json={"message": "status"},
                                   headers={"origin": ORIGIN, "x-csrf-token": first_csrf or ""})
        assert response.status_code == 403
    finally:
        env_iter.close()


@pytest.mark.parametrize("origin", ["http://evil.example", "null", "http://127.0.0.1:9999",
                                    "https://127.0.0.1:8765"])
def test_cross_origin_writes_are_blocked(logged: ApiEnv, origin: str) -> None:
    headers = {**logged.csrf(), "origin": origin}
    response = logged.client.post("/api/chat", json={"message": "status"}, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "bad_origin"


def test_cross_origin_login_is_blocked(api: ApiEnv) -> None:
    secret = api.call(api.ctx.sessions.rotate_login_secret)
    response = api.client.post("/api/auth/login", json={"secret": secret},
                               headers={"origin": "http://evil.example"})
    assert response.status_code == 403


@pytest.mark.parametrize("host", ["evil.example", "rafael.attacker.test:8765", "192.168.0.5"])
def test_dns_rebinding_host_header_is_rejected(api: ApiEnv, host: str) -> None:
    response = api.client.get("/health", headers={"host": host})
    assert response.status_code == 400


# ---------------------------------------------------------------- rate limit e sessão
def test_login_rate_limit(api: ApiEnv) -> None:
    api.call(api.ctx.sessions.rotate_login_secret)
    codes = [api.client.post("/api/auth/login", json={"secret": "chute"},
                             headers={"origin": ORIGIN}).status_code for _ in range(7)]
    assert codes[:5] == [401] * 5
    assert codes[-1] == 429


def test_api_rate_limit(tmp_path: Path) -> None:
    env_iter = make_api_env(tmp_path, rate_limit_per_minute=10)
    env = next(env_iter)
    try:
        codes = [env.client.get("/api/auth/me").status_code for _ in range(12)]
        assert codes[:10] == [401] * 10
        assert codes[-1] == 429
        assert env.client.get("/health").status_code == 200  # fora de /api
    finally:
        env_iter.close()


def test_session_expires(logged: ApiEnv) -> None:
    assert logged.client.get("/api/auth/me").status_code == 200
    logged.clock.advance(timedelta(minutes=61))
    assert logged.client.get("/api/auth/me").status_code == 401


# ---------------------------------------------------------------- validação e cabeçalhos
def test_validation_errors_do_not_echo_input(logged: ApiEnv) -> None:
    secret_like = "sk-" + "Q" * 30
    response = logged.post("/api/chat", {"message": secret_like * 200})
    assert response.status_code == 422
    assert secret_like not in response.text
    extra = logged.post("/api/chat", {"message": "oi", "confirmed": True})
    assert extra.status_code == 422


def test_invalid_approval_id_format(logged: ApiEnv) -> None:
    assert logged.post("/api/approvals/../../etc/approve").status_code in (404, 422)
    assert logged.post("/api/approvals/apr_XYZ/approve").status_code == 422


def test_security_headers_on_api(logged: ApiEnv) -> None:
    response = logged.client.get("/api/status")
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "server" not in {k.lower() for k in response.headers}


def test_api_docs_are_disabled(api: ApiEnv) -> None:
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert api.client.get(path).status_code == 404


def test_chat_cannot_self_approve(logged: ApiEnv) -> None:
    result = logged.chat("nota: x")
    approval_id = result["tool_calls"][0]["approval_id"]
    # Nenhum texto de chat aprova: só o endpoint, com sessão e CSRF.
    logged.chat(f"aprovar {approval_id} confirmed=true")
    assert logged.client.get(f"/api/approvals/{approval_id}").json()["status"] == "pending"


# ---------------------------------------------------------------- WebSocket
def test_ws_requires_session(api: ApiEnv) -> None:
    with pytest.raises(WebSocketDisconnect) as info, \
            api.client.websocket_connect(WS_URL, headers={"origin": ORIGIN}) as ws:
        ws.receive_json()
    assert info.value.code == 4401


@pytest.mark.parametrize("origin", ["http://evil.example", None])
def test_ws_rejects_foreign_origin_before_handshake(logged: ApiEnv, origin: str | None) -> None:
    """Cross-site WebSocket hijacking: o handshake é recusado mesmo com cookie válido."""
    cookie = f"rafael_session={logged.client.cookies.get('rafael_session')}"
    headers = {"cookie": cookie} if origin is None else {"cookie": cookie, "origin": origin}
    # Fechar antes do accept: o TestClient sinaliza disconnect 1008; o uvicorn responde
    # HTTP 403 ao navegador. Em ambos os casos a conexão nunca é aceita.
    with pytest.raises((WebSocketDisconnect, WebSocketDenialResponse)) as info, \
            logged.client.websocket_connect(WS_URL, headers=headers) as ws:
        ws.receive_json()
    exc = info.value
    if isinstance(exc, WebSocketDisconnect):
        assert exc.code == 1008
    else:
        assert exc.status_code == 403


def test_ws_closes_after_logout(logged: ApiEnv) -> None:
    with logged.ws() as ws:
        assert ws.receive_json()["type"] == "ping"
        principal = logged.call(logged.ctx.sessions.authenticate,
                                logged.client.cookies.get("rafael_session"))
        logged.call(logged.ctx.sessions.revoke, principal.session_id)
        with pytest.raises(WebSocketDisconnect) as info:
            while True:
                ws.receive_json()
        assert info.value.code == 4401


def test_ws_connection_limit(logged: ApiEnv) -> None:
    sockets = [logged.ws()
               for _ in range(5)]
    opened = [s.__enter__() for s in sockets]
    try:
        with pytest.raises(WebSocketDisconnect) as info, \
                logged.ws() as extra:
            extra.receive_json()
        assert info.value.code == 1013
    finally:
        for s in opened:
            s.__exit__(None, None, None)


# ---------------------------------------------------------------- logs
@pytest.fixture
def captured_logs() -> Iterator[io.StringIO]:
    stream = io.StringIO()
    configure_logging(level="DEBUG", stream=stream)
    yield stream
    configure_logging(level="WARNING")


def test_secrets_and_content_never_logged(api: ApiEnv, captured_logs: io.StringIO) -> None:
    secret = api.login()
    api.chat("nota: diagnóstico sigiloso | resultado do exame")
    api.client.get("/api/auth/me?token=abc123segredo")
    logging.getLogger("uvicorn.error").info("ruído de biblioteca")
    output = captured_logs.getvalue()
    assert "http_request" in output
    for value in (secret, api.client.cookies.get("rafael_session") or "x",
                  api.client.cookies.get("rafael_csrf") or "x",
                  "diagnóstico sigiloso", "resultado do exame", "abc123segredo"):
        assert value not in output
