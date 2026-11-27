from __future__ import annotations

from actions import connected_assistance as module


def test_status_is_disconnected_and_noninvasive() -> None:
    result = module.connected_assistance("status")
    assert result["ok"] is True
    assert result["browser_or_account_started"] is False
    assert result["remote_read"] is False
    assert result["remote_write"] is False


def test_search_preview_never_uses_network_or_opens_browser() -> None:
    result = module.connected_assistance("browse_preview", query="Python segurança", provider="duckduckgo")
    assert result["ok"] is True
    assert result["network_used"] is False
    assert result["url"].startswith("https://duckduckgo.com/")
    assert result["action"] == "preview"


def test_open_search_requires_confirmation(monkeypatch) -> None:
    called = []
    monkeypatch.setattr(module, "browser_control", lambda params: called.append(params) or "opened")
    denied = module.connected_assistance("open_search", query="test")
    assert denied["requires_confirmation"] is True
    assert called == []
    accepted = module.connected_assistance("open_search", query="test", confirmed=True)
    assert accepted["opened"] is True
    assert called[0]["action"] == "go_to"


def test_form_preview_masks_sensitive_values_and_never_fills() -> None:
    result = module.connected_assistance(
        "form_preview", url="https://example.com/form", fields={"nome": "Alice", "senha": "nao-mostrar"}
    )
    assert result["ok"] is True
    assert result["filled"] is False
    assert result["submitted"] is False
    assert result["fields"][1]["value"] == "[protegido]"


def test_email_and_meeting_save_are_local_and_require_confirmation(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(module, "_DRAFT_ROOT", tmp_path)
    denied = module.connected_assistance("email_save", subject="Reunião", body="Olá")
    assert denied["requires_confirmation"] is True
    saved = module.connected_assistance("email_save", subject="Reunião", body="Olá", confirmed=True)
    assert saved["sent"] is False
    assert saved["saved"].endswith(".eml")
    meeting = module.connected_assistance("meeting_save", topic="Planejamento", confirmed=True)
    assert meeting["external_event_created"] is False
    assert meeting["saved"].endswith(".ics")


def test_email_send_is_explicitly_blocked() -> None:
    result = module.connected_assistance("email_send", recipients=["test@example.com"], subject="Teste")
    assert result["blocked"] is True
    assert result["email"]["sent"] is False
