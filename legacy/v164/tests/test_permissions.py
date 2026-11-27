"""Liberação do controle do PC por tempo: dada pela pessoa, limitada, sem ações destrutivas."""
from types import SimpleNamespace

import pytest

import main
from core import human_approval as ha


@pytest.fixture(autouse=True)
def _clean(tmp_path, monkeypatch):
    monkeypatch.setattr(ha, "AUDIT_PATH", tmp_path / "audit.jsonl")
    ha.revoke_grants()
    yield
    ha.revoke_grants()


def _deny(text, timeout):
    raise AssertionError("não devia perguntar")


@pytest.mark.parametrize("text, expected", [
    ("libere o controle do PC por 30 minutos", ("grant", 30.0)),
    ("Rafael, pode liberar o acesso completo ao computador por 2 horas", ("grant", 120.0)),
    ("autorizo o controle do computador", ("grant", 30.0)),
    ("revogue as permissões", ("revoke", 0.0)),
    ("tire o controle do pc", ("revoke", 0.0)),
    ("quais permissões você tem?", ("status", 0.0)),
    ("abra o bloco de notas", None),
    ("libere espaço no disco", None),
])
def test_parse_permission_command(text, expected):
    assert main.parse_permission_command(text) == expected


def test_grant_allows_scope_without_asking():
    ha.grant_scope("pc", 30)
    for name, args in [("computer_control", {"action": "type", "text": "oi"}),
                       ("file_controller", {"action": "create_file", "path": "a.txt", "confirmed": True}),
                       ("screen_vision", {"action": "click_text", "text": "OK"}),
                       ("minecraft_studio", {"action": "build", "confirmed": True})]:
        assert ha.gate_tool_call(name, args, _deny).allowed, name


def test_grant_never_covers_destructive_or_out_of_scope():
    ha.grant_scope("pc", 30)
    asked = []

    def ask(text, timeout):
        asked.append(text)
        return False

    for name, args in [("file_controller", {"action": "delete", "path": "x", "confirmed": True}),
                       ("desktop_control", {"action": "clean", "confirmed": True}),
                       ("file_controller", {"action": "write", "path": "x", "overwrite": True, "confirmed": True}),
                       ("send_message", {"receiver": "Ana", "message_text": "oi"}),
                       ("system_maintenance", {"action": "cleanup", "confirmed": True}),
                       ("quick_actions", {"action": "shutdown", "confirmed": True})]:
        assert ha.gate_tool_call(name, args, ask).allowed is False, name
    assert len(asked) == 6


def test_grant_is_capped_and_expires(monkeypatch):
    now = {"t": 1000.0}
    monkeypatch.setattr(ha.time, "monotonic", lambda: now["t"])
    assert ha.grant_scope("pc", 10_000) == ha.MAX_GRANT_MINUTES * 60
    now["t"] += ha.MAX_GRANT_MINUTES * 60 + 1
    assert ha.session_remaining() == 0
    assert ha.gate_tool_call("computer_control", {"action": "type"}, lambda t, s: False).allowed is False


def test_revoke_ends_grant():
    ha.grant_scope("pc", 30)
    ha.revoke_grants()
    assert ha.gate_tool_call("computer_control", {"action": "click"}, lambda t, s: False).allowed is False


def test_model_cannot_grant_itself():
    """Nenhuma ferramenta do catálogo concede permissão; só o texto da pessoa."""
    from core.tool_catalog import TOOL_DECLARATIONS
    from core import skill_proxy

    names = {t["name"] for t in TOOL_DECLARATIONS}
    assert not any("permission" in n or "grant" in n for n in names)
    # use_skill rodando qualquer skill com "libere o controle" não libera nada
    assert "error" in skill_proxy.prepare_call({"skill": "grant_scope"})


class _UI:
    muted = True

    def __init__(self):
        self.logs = []

    def write_log(self, message):
        self.logs.append(str(message))


def test_user_text_grants_and_reports():
    core = object.__new__(main.JarvisLive)
    core.ui = _UI()
    assert core._handle_permission_command("libere o controle do pc por 15 minutos") is True
    assert "liberado até" in core.ui.logs[-1] and 0 < ha.session_remaining() <= 15 * 60
    assert core._handle_permission_command("quais permissões") is True
    assert "mais" in core.ui.logs[-1]
    assert core._handle_permission_command("revogar permissões") is True
    assert ha.session_remaining() == 0
    assert core._handle_permission_command("que horas são") is False


def test_audit_records_grant_and_use():
    import json

    ha.grant_scope("pc", 5)
    ha.gate_tool_call("open_app", {"app_name": "Notepad", "confirmed": True}, _deny)
    rows = [json.loads(line) for line in ha.AUDIT_PATH.read_text(encoding="utf-8").splitlines()]
    assert rows[0]["reason"] == "user_grant" and rows[-1]["decision"] == "session_grant"


@pytest.mark.parametrize("text", [
    "libere o controle do pc para sempre",
    "Rafael, libere o acesso ilimitado ao computador",
    "autorizo o controle do computador permanentemente",
])
def test_parse_permanent_grant(text):
    assert main.parse_permission_command(text) == ("grant_permanent", 0.0)


def test_permanent_grant_survives_restart_until_revoked():
    from core import secret_store

    core = object.__new__(main.JarvisLive)
    core.ui = _UI()
    assert core._handle_permission_command("libere o controle do pc para sempre")
    assert "até você revogar" in core.ui.logs[-1]
    assert secret_store.get_secret(ha.PERMANENT_SECRET) == "always"   # no cofre, não em arquivo
    ha._permanent_cache["at"] = -1e9                                    # simula reinício
    assert ha.gate_tool_call("computer_control", {"action": "type", "text": "x"}, _deny).allowed
    assert ha.gate_tool_call("screen_vision", {"action": "click_text", "text": "OK"}, _deny).allowed
    asked = []
    assert not ha.gate_tool_call("file_controller", {"action": "delete", "path": "x", "confirmed": True},
                                 lambda t, s: asked.append(t) or False).allowed
    assert not ha.gate_tool_call("send_message", {"receiver": "Ana", "message_text": "oi"},
                                 lambda t, s: asked.append(t) or False).allowed
    assert len(asked) == 2
    assert core._handle_permission_command("revogue as permissões")
    assert secret_store.get_secret(ha.PERMANENT_SECRET) == ""
    assert not ha.gate_tool_call("computer_control", {"action": "type"}, lambda t, s: False).allowed
