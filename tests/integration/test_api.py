"""Fluxos da API e do dashboard, de ponta a ponta, com o provider mock."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from api_support import ORIGIN, ApiEnv, make_api_env


# ---------------------------------------------------------------- saúde e páginas
def test_health_and_ready(api: ApiEnv) -> None:
    assert api.client.get("/health").json() == {"status": "ok"}
    ready = api.client.get("/ready")
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready", "checks": {
        "database": True, "migrations": True, "background_tasks": True}}


def test_dashboard_is_served_with_strict_csp(api: ApiEnv) -> None:
    page = api.client.get("/")
    assert page.status_code == 200
    assert "<title>Rafael</title>" in page.text
    csp = page.headers["content-security-policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "unsafe-inline" not in csp
    assert api.client.get("/static/app.js").status_code == 200


def test_friendly_error_pages(api: ApiEnv) -> None:
    page = api.client.get("/nao-existe")
    assert page.status_code == 404
    assert page.headers["content-type"].startswith("text/html")
    assert "Voltar ao painel" in page.text
    api_404 = api.client.get("/api/nao-existe")
    assert api_404.status_code == 404
    assert api_404.json()["error"]["code"] == "http_404"
    assert api_404.json()["correlation_id"]


def test_correlation_id_echo_and_generation(api: ApiEnv) -> None:
    given = api.client.get("/health", headers={"x-request-id": "teste_123456"})
    assert given.headers["x-request-id"] == "teste_123456"
    invalid = api.client.get("/health", headers={"x-request-id": "<script>"})
    assert invalid.headers["x-request-id"].startswith("req_")


# ---------------------------------------------------------------- login
def test_login_sets_hardened_cookies(api: ApiEnv) -> None:
    secret = api.call(api.ctx.sessions.rotate_login_secret)
    response = api.client.post("/api/auth/login", json={"secret": secret},
                               headers={"origin": ORIGIN})
    assert response.status_code == 200
    cookies = response.headers.get_list("set-cookie")
    session = next(c for c in cookies if c.startswith("rafael_session="))
    csrf = next(c for c in cookies if c.startswith("rafael_csrf="))
    assert "HttpOnly" in session and "SameSite=strict" in session and "Path=/" in session
    assert "HttpOnly" not in csrf and "SameSite=strict" in csrf
    assert secret not in response.text
    assert api.client.get("/api/auth/me").json()["user_id"] == "local"


def test_wrong_secret(api: ApiEnv) -> None:
    api.call(api.ctx.sessions.rotate_login_secret)
    response = api.client.post("/api/auth/login", json={"secret": "chute"},
                               headers={"origin": ORIGIN})
    assert response.status_code == 401
    assert "rafael_session" not in response.headers.get("set-cookie", "")


def test_logout_invalidates_session(logged: ApiEnv) -> None:
    old_cookie = logged.client.cookies.get("rafael_session")
    assert logged.post("/api/auth/logout").status_code == 204
    assert logged.client.get("/api/auth/me").status_code == 401
    logged.client.cookies.set("rafael_session", old_cookie or "")
    assert logged.client.get("/api/auth/me").status_code == 401


def test_revoke_all(logged: ApiEnv) -> None:
    response = logged.post("/api/auth/revoke-all")
    assert response.status_code == 200
    assert response.json()["revoked_sessions"] >= 1
    assert logged.client.get("/api/auth/me").status_code == 401


# ---------------------------------------------------------------- chat + aprovação
def test_chat_read_only_tool(logged: ApiEnv) -> None:
    result = logged.chat("status")
    assert result["status"] == "completed"
    assert result["session_id"].startswith("chat_")
    assert result["correlation_id"].startswith("req_")
    [call] = result["tool_calls"]
    assert call["tool"] == "get_system_status" and call["status"] == "success"
    assert result["reply"].startswith("Feito")


def test_chat_help_without_tools(logged: ApiEnv) -> None:
    result = logged.chat("olá, tudo bem?")
    assert result["tool_calls"] == []
    assert "modo mock" in result["reply"]


def test_note_needs_dashboard_approval(logged: ApiEnv) -> None:
    result = logged.chat("nota: Mercado | pão e café")
    assert result["status"] == "pending_approval"
    [call] = result["tool_calls"]
    assert call["status"] == "pending_approval"
    assert "Aguardando sua aprovação" in result["reply"]
    assert "criada" not in result["reply"].lower()

    [pending] = logged.client.get("/api/approvals").json()
    assert pending["id"] == call["approval_id"]
    assert pending["arguments"] == {"title": "Mercado", "body": "pão e café"}
    assert pending["effect_class"] == "local_write"
    assert pending["payload_hash"].startswith("sha256:")

    approved = logged.post(f"/api/approvals/{pending['id']}/approve")
    assert approved.status_code == 200
    assert approved.json()["outcome"]["status"] == "success"
    assert logged.client.get("/api/approvals").json() == []

    again = logged.post(f"/api/approvals/{pending['id']}/approve")
    assert again.status_code == 403
    assert again.json()["error"]["code"] == "approval_already_used"

    listed = logged.chat("notas", result["session_id"])
    assert listed["tool_calls"][0]["status"] == "success"
    assert listed["session_id"] == result["session_id"]


def test_reject(logged: ApiEnv) -> None:
    call = logged.chat("nota: descartar")["tool_calls"][0]
    response = logged.post(f"/api/approvals/{call['approval_id']}/reject")
    assert response.json() == {"approval_id": call["approval_id"], "status": "rejected"}
    assert logged.client.get(f"/api/approvals/{call['approval_id']}").json()["status"] \
        == "rejected"


def test_reminder_via_chat_and_due_event(logged: ApiEnv) -> None:
    call = logged.chat("lembrete em 5 minutos: beber água")["tool_calls"][0]
    assert call["status"] == "pending_approval"
    assert logged.post(f"/api/approvals/{call['approval_id']}/approve").json()[
        "outcome"]["status"] == "success"
    with logged.ws() as ws:
        logged.clock.advance(timedelta(minutes=6))
        assert logged.call(logged.ctx.reminders.tick) == 1
        event = ws.receive_json()
        while event["type"] == "ping":
            event = ws.receive_json()
        assert event["type"] == "reminder.due"
        assert event["data"]["text"] == "beber água"


def test_websocket_receives_approval_events(logged: ApiEnv) -> None:
    with logged.ws() as ws:
        logged.chat("nota: via ws")
        event = ws.receive_json()
        while event["type"] == "ping":
            event = ws.receive_json()
        assert event["type"] == "approval.created"
        assert event["data"]["tool"] == "create_note"


def test_list_files_via_chat(logged: ApiEnv) -> None:
    result = logged.chat("arquivos docs")
    assert result["tool_calls"][0]["status"] == "success"
    blocked = logged.chat("arquivos docs/../../")
    assert blocked["tool_calls"][0]["status"] == "error"
    assert blocked["reply"].startswith("Não consegui")


# ---------------------------------------------------------------- Ollama indisponível
def test_ollama_down_gives_clear_error(tmp_path: Path) -> None:
    env_iter = make_api_env(tmp_path, llm_provider="ollama",
                            llm_base_url="http://127.0.0.1:9/v1", llm_max_retries=0)
    env = next(env_iter)
    try:
        env.login()
        response = env.post("/api/chat", {"message": "oi"})
        assert response.status_code == 502
        assert "Ollama" in response.json()["error"]["message"]
        status = env.client.get("/api/status").json()
        assert status["llm_model"] == "qwen2.5:3b"
    finally:
        env_iter.close()


def test_ollama_down_with_mock_fallback(tmp_path: Path) -> None:
    env_iter = make_api_env(tmp_path, llm_provider="ollama", llm_fallback="mock",
                            llm_base_url="http://127.0.0.1:9/v1", llm_max_retries=0)
    env = next(env_iter)
    try:
        env.login()
        result = env.chat("status")
        assert result["provider"] == "mock"
        assert result["tool_calls"][0]["status"] == "success"
    finally:
        env_iter.close()


# ---------------------------------------------------------------- leitura de estado
def test_tools_status_audit_metrics(logged: ApiEnv) -> None:
    tools = {t["name"]: t for t in logged.client.get("/api/tools").json()}
    assert tools["create_note"]["policy"] == "require_approval"
    assert tools["list_notes"]["policy"] == "allow"

    status = logged.client.get("/api/status").json()
    assert status["llm_provider"] == "mock"
    assert status["permission_profile"] == "strict"
    assert status["file_roots"] == ["docs"]

    logged.chat("status")
    audit = logged.client.get("/api/audit?limit=10").json()
    assert any(r["event_type"] == "tool.executed" for r in audit)
    assert all(r["user_id"] == "local" for r in audit)

    metrics = logged.client.get("/api/metrics").json()
    assert any(key.startswith("http POST /api/chat 200") for key in metrics)
