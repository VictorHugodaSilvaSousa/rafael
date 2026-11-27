"""API das ações sensíveis: aprovação reforçada pelo painel e controles diretos."""

from __future__ import annotations

from pathlib import Path

from api_support import ORIGIN, ApiEnv, FakeSystemBackend, make_api_env


def test_system_state_requires_session(api: ApiEnv) -> None:
    assert api.client.get("/api/system").status_code == 401
    assert api.client.post("/api/system/cancel-shutdown",
                           headers={"origin": ORIGIN}).status_code == 401


def test_system_state(logged: ApiEnv) -> None:
    state = logged.client.get("/api/system").json()
    assert state["sensitive_actions_enabled"] is True
    assert state["platform_supported"] is True
    assert state["pending_shutdown"] is None
    assert state["message_channels"] == {}


def test_reinforced_approval_via_api(tmp_path: Path) -> None:
    backend = FakeSystemBackend()
    env_iter = make_api_env(tmp_path, backend=backend)
    env = next(env_iter)
    try:
        env.login()
        call = env.chat("lixeira docs/a.txt")["tool_calls"][0]
        assert call["status"] == "pending_approval"
        approval_id = call["approval_id"]
        [pending] = env.client.get("/api/approvals").json()
        assert pending["effect_class"] == "destructive"

        no_confirm = env.post(f"/api/approvals/{approval_id}/approve")
        assert no_confirm.status_code == 403
        assert no_confirm.json()["error"]["code"] == "reinforced_confirmation_required"
        wrong = env.post(f"/api/approvals/{approval_id}/approve", {"confirmation": "sim"})
        assert wrong.status_code == 403
        assert not [c for c in backend.calls if c[0] == "recycle"]

        ok = env.post(f"/api/approvals/{approval_id}/approve", {"confirmation": "CONFIRMAR"})
        assert ok.status_code == 200
        assert ok.json()["outcome"]["status"] == "success"
        assert [c[0] for c in backend.calls] == ["recycle"]
        assert not (env.files_root / "a.txt").exists()
    finally:
        env_iter.close()


def test_shutdown_and_cancel_button(tmp_path: Path) -> None:
    backend = FakeSystemBackend()
    env_iter = make_api_env(tmp_path, backend=backend)
    env = next(env_iter)
    try:
        env.login()
        call = env.chat("desligar")["tool_calls"][0]
        env.post(f"/api/approvals/{call['approval_id']}/approve", {"confirmation": "CONFIRMAR"})
        assert env.client.get("/api/system").json()["pending_shutdown"]["restart"] is False
        no_csrf = env.client.post("/api/system/cancel-shutdown", headers={"origin": ORIGIN})
        assert no_csrf.status_code == 403
        assert env.post("/api/system/cancel-shutdown").json() == {"cancelled": True}
        assert env.client.get("/api/system").json()["pending_shutdown"] is None
        events = [e["event_type"] for e in env.client.get("/api/audit").json()]
        assert "system.cancel_shutdown" in events
    finally:
        env_iter.close()


def test_open_program_via_chat(tmp_path: Path) -> None:
    backend = FakeSystemBackend()
    env_iter = make_api_env(tmp_path, backend=backend)
    env = next(env_iter)
    try:
        env.login()
        call = env.chat("abrir Bloco de Notas")["tool_calls"][0]
        assert call["status"] == "pending_approval"
        assert "notepad" in call["summary"]
        assert not [c for c in backend.calls if c[0] == "launch"]
        env.post(f"/api/approvals/{call['approval_id']}/approve")
        assert ("launch", "notepad") in backend.calls
    finally:
        env_iter.close()


def test_sensitive_actions_can_be_turned_off(tmp_path: Path) -> None:
    backend = FakeSystemBackend()
    env_iter = make_api_env(tmp_path, backend=backend, sensitive_actions_enabled=False)
    env = next(env_iter)
    try:
        env.login()
        result = env.chat("desligar")
        assert result["tool_calls"] == []  # desligada: nem é oferecida ao modelo
        tools = {t["name"]: t for t in env.client.get("/api/tools").json()}
        assert tools["shutdown_computer"]["enabled"] is False
        assert tools["shutdown_computer"]["policy"] == "deny"
        assert env.client.get("/api/system").json()["platform_supported"] is False
        assert not backend.calls
    finally:
        env_iter.close()
