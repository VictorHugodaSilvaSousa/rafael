"""confirmed=true do modelo não é consentimento: a pessoa aprova na tela (falha fechada)."""
import asyncio
import json
from types import SimpleNamespace

import pytest

from core import human_approval as approval


@pytest.fixture(autouse=True)
def _isolated_audit(tmp_path, monkeypatch):
    monkeypatch.setattr(approval, "AUDIT_PATH", tmp_path / "approval_audit.jsonl")
    approval.revoke_grants()
    yield
    approval.revoke_grants()


def _audit_lines():
    if not approval.AUDIT_PATH.exists():
        return []
    return [json.loads(line) for line in approval.AUDIT_PATH.read_text(encoding="utf-8").splitlines()]


def _asker(answer):
    calls = []

    def ask(text, timeout):
        calls.append(text)
        return answer

    return ask, calls


def test_plain_call_passes_without_asking():
    ask, calls = _asker(False)
    decision = approval.gate_tool_call("web_search", {"query": "clima"}, ask)
    assert decision.allowed and not decision.asked
    assert calls == []
    assert _audit_lines() == []


@pytest.mark.parametrize("flags", [
    {"confirmed": True}, {"confirmed": "yes"}, {"confirm": True}, {"approved": "sim"}, {"confirmed": 1},
])
def test_model_confirmation_is_denied_without_human(flags):
    ask, calls = _asker(False)
    args = {"action": "cleanup", "paths": ["C:/x"], **flags}
    decision = approval.gate_tool_call("system_maintenance", args, ask)
    assert decision.allowed is False
    assert len(calls) == 1
    assert not set(approval.CONFIRM_KEYS) & set(decision.args)
    assert "NÃO executada" in decision.message
    assert _audit_lines()[-1]["decision"] == "denied"


def test_human_approval_keeps_the_flag():
    ask, calls = _asker(True)
    args = {"action": "shutdown", "confirmed": True}
    decision = approval.gate_tool_call("quick_actions", args, ask)
    assert decision.allowed and decision.asked
    assert decision.args["confirmed"] is True
    assert _audit_lines()[-1] == {**_audit_lines()[-1], "tool": "quick_actions", "decision": "approved"}


def test_false_flag_does_not_ask():
    ask, calls = _asker(True)
    decision = approval.gate_tool_call("quick_actions", {"action": "shutdown", "confirmed": False}, ask)
    assert decision.allowed and calls == []


def test_no_ui_fails_closed():
    decision = approval.gate_tool_call("send_message", {"receiver": "Ana", "message_text": "oi"}, None)
    assert decision.allowed is False
    assert _audit_lines()[-1]["decision"] == "no_ui"


def test_dialog_error_counts_as_denied():
    def broken(text, timeout):
        raise RuntimeError("janela fechada")

    decision = approval.gate_tool_call("send_message", {"receiver": "Ana", "message_text": "oi"}, broken)
    assert decision.allowed is False


def test_send_message_always_asks_and_shows_what_will_be_sent():
    ask, calls = _asker(False)
    decision = approval.gate_tool_call(
        "send_message", {"receiver": "Ana", "platform": "whatsapp", "message_text": "chego às 8"}, ask
    )
    assert decision.allowed is False
    assert "Ana" in calls[0] and "chego às 8" in calls[0] and "whatsapp" in calls[0]


def test_send_message_asks_every_time():
    ask, calls = _asker(True)
    for _ in range(2):
        assert approval.gate_tool_call("send_message", {"receiver": "Ana", "message_text": "oi"}, ask).allowed
    assert len(calls) == 2


def test_computer_control_input_actions_ask_once_per_grant_window():
    ask, calls = _asker(True)
    assert approval.gate_tool_call("computer_control", {"action": "type", "text": "olá"}, ask).allowed
    assert approval.gate_tool_call("computer_control", {"action": "click", "x": 1, "y": 2}, ask).allowed
    assert len(calls) == 1
    assert _audit_lines()[-1]["decision"] == "grant"


def test_computer_control_read_only_actions_do_not_ask():
    ask, calls = _asker(False)
    for action in ("screenshot", "screen_find", "wait", "scroll", "move", "focus_window"):
        assert approval.gate_tool_call("computer_control", {"action": action}, ask).allowed
    assert calls == []


def test_denied_computer_control_does_not_create_grant():
    ask, calls = _asker(False)
    assert not approval.gate_tool_call("computer_control", {"action": "hotkey", "keys": "alt+f4"}, ask).allowed
    assert not approval.gate_tool_call("computer_control", {"action": "hotkey", "keys": "alt+f4"}, ask).allowed
    assert len(calls) == 2


def test_dialog_text_hides_secrets_and_audit_has_no_values():
    ask, calls = _asker(False)
    approval.gate_tool_call(
        "send_message",
        {"receiver": "Ana", "message_text": "segredo-da-mensagem", "api_key": "AIzaXYZ", "confirmed": True},
        ask,
    )
    assert "AIzaXYZ" not in calls[0]
    raw = approval.AUDIT_PATH.read_text(encoding="utf-8")
    assert "segredo-da-mensagem" not in raw and "Ana" not in raw


class _FakeUI:
    muted = False

    def __init__(self, answer):
        self.answer = answer
        self.logs = []
        self.asked = []

    def ask_approval(self, text, timeout):
        self.asked.append(text)
        return self.answer

    def write_log(self, message):
        self.logs.append(str(message))

    def set_state(self, state):
        pass


def _run_router(monkeypatch, ui, name, args):
    import main
    from core import tool_router

    sent = []
    monkeypatch.setattr(tool_router, "send_message", lambda **kw: sent.append(kw) or "sent", raising=False)
    core = object.__new__(main.JarvisLive)
    core.ui = ui
    core.speak_error = lambda *a, **k: None
    fc = SimpleNamespace(id="1", name=name, args=args)
    response = asyncio.run(core._execute_tool_impl(fc))
    return response, sent


def test_router_does_not_send_message_when_human_denies(monkeypatch):
    ui = _FakeUI(answer=False)
    response, sent = _run_router(monkeypatch, ui, "send_message", {"receiver": "Ana", "message_text": "oi"})
    assert sent == []
    assert response.response["result"]["approved"] is False
    assert len(ui.asked) == 1


def test_router_sends_message_after_human_approval(monkeypatch):
    ui = _FakeUI(answer=True)
    response, sent = _run_router(monkeypatch, ui, "send_message", {"receiver": "Ana", "message_text": "oi"})
    assert len(sent) == 1
    assert sent[0]["parameters"]["receiver"] == "Ana"


def test_ui_ask_approval_refuses_the_ui_thread():
    import ui as ui_module

    facade = object.__new__(ui_module.JarvisUI)
    with pytest.raises(RuntimeError):
        facade.ask_approval("x", 1)
