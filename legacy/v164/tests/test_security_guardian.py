from actions import security_guardian as guardian


def test_guardian_start_is_disabled_without_network_worker():
    result = guardian.security_guardian("start", True, 5)
    assert result["ok"] is False
    assert result["disabled"] is True
    assert result["network_monitoring"] is False


def test_guardian_status_is_defensive_and_local_only():
    result = guardian.security_guardian("status")
    assert result["ok"] is True
    assert result["defensive_only"] is True
    assert result["network_monitoring"] is False
    assert "não substitui antivírus ou firewall" in result["not_capabilities"]


def test_guardian_check_keeps_local_checks():
    result = guardian.security_guardian("check")
    assert result["ok"] is True
    assert result["network_monitoring"] is False
    assert "login" in result
    assert "startup" in result


def test_guardian_panic_keeps_manual_lock_path(monkeypatch):
    # Nunca bloquear o PC de verdade nos testes: simula o secure_leave.
    calls = []
    monkeypatch.setattr(guardian, "secure_leave",
                        lambda confirmed=False: calls.append(confirmed) or {"ok": True})
    result = guardian.security_guardian("panic", True)
    assert result["ok"] is True
    assert "bloqueado" in result["message"].lower()
    assert calls == [True]


def test_guardian_invalid_action_is_safe():
    result = guardian.security_guardian("invalid")
    assert result["ok"] is False
