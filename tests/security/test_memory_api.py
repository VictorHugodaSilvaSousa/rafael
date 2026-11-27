"""API de memória e histórico: autenticação, CSRF, confirmação e isolamento."""

from __future__ import annotations

import pytest

from api_support import ORIGIN, ApiEnv

PROTECTED_GET = ["/api/memory", "/api/memory/settings", "/api/memory/export",
                 "/api/memory/history", "/api/chat/sessions", "/api/chat/sessions/chat_x"]


@pytest.mark.parametrize("path", PROTECTED_GET)
def test_reads_require_session(api: ApiEnv, path: str) -> None:
    assert api.client.get(path).status_code == 401


def test_writes_require_csrf(logged: ApiEnv) -> None:
    no_csrf = {"origin": ORIGIN}
    assert logged.client.put("/api/memory/settings", json={"enabled": True},
                             headers=no_csrf).status_code == 403
    assert logged.client.post("/api/memory", json={"content": "x"},
                              headers=no_csrf).status_code == 403


def test_full_flow(logged: ApiEnv) -> None:
    assert logged.client.get("/api/memory/settings").json()["enabled"] is False
    put = logged.client.put("/api/memory/settings", json={"enabled": True, "retention_days": 90},
                            headers=logged.csrf())
    assert put.json() == {"enabled": True, "retention_days": 90, "allow_remote": False}

    added = logged.post("/api/memory", {"content": "Prefiro café sem açúcar",
                                        "category": "preference"})
    assert added.status_code == 200
    memory_id = added.json()["id"]
    assert [m["content"] for m in logged.client.get("/api/memory").json()] == [
        "Prefiro café sem açúcar"]

    export = logged.client.get("/api/memory/export")
    assert "attachment" in export.headers["content-disposition"]
    assert export.json()["memories"][0]["id"] == memory_id

    assert logged.client.delete(f"/api/memory/{memory_id}",
                                headers=logged.csrf()).status_code == 200
    actions = [h["action"] for h in logged.client.get("/api/memory/history").json()]
    assert actions[:3] == ["deleted", "exported", "created"]


def test_secret_refused_via_api(logged: ApiEnv) -> None:
    response = logged.post("/api/memory", {"content": "minha senha: abc12345"})
    assert response.status_code == 422
    assert "abc12345" not in response.text


def test_delete_all_requires_typed_confirmation(logged: ApiEnv) -> None:
    logged.post("/api/memory", {"content": "algo"})
    assert logged.post("/api/memory/delete-all", {"confirm": "sim"}).status_code == 422
    assert logged.post("/api/memory/delete-all", {}).status_code == 422
    assert logged.post("/api/memory/delete-all", {"confirm": "APAGAR"}).json() == {"deleted": 1}


def test_chat_history_endpoints(logged: ApiEnv) -> None:
    first = logged.chat("status")
    sessions = logged.client.get("/api/chat/sessions").json()
    assert sessions[0]["session_id"] == first["session_id"]
    assert sessions[0]["title"] == "status"
    messages = logged.client.get(f"/api/chat/sessions/{first['session_id']}").json()
    assert [m["role"] for m in messages] == ["user", "assistant"]
    assert logged.post("/api/chat/history/delete-all", {"confirm": "APAGAR"}).json()[
        "deleted"] == 2
    assert logged.client.get("/api/chat/sessions").json() == []


def test_invalid_ids(logged: ApiEnv) -> None:
    assert logged.client.delete("/api/memory/../x", headers=logged.csrf()).status_code in (
        404, 405, 422)
    assert logged.client.get("/api/chat/sessions/..%2Fx").status_code in (404, 422)
