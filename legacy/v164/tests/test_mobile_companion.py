from actions import mobile_companion as bridge


def test_bridge_is_disabled_by_default(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge, "_STATE_FILE", tmp_path / "mobile.json")
    bridge._stop()
    status = bridge.mobile_companion("status")
    assert status["active"] is False
    assert status["pairing_ready"] is False


def test_pairing_requires_explicit_confirmation(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge, "_STATE_FILE", tmp_path / "mobile.json")
    bridge._stop()
    denied = bridge.mobile_companion("prepare", confirmed=False)
    assert denied["ok"] is False
    created = bridge.mobile_companion("prepare", confirmed=True)
    assert created["ok"] is True
    assert len(created["pairing_code"]) >= 24
    assert bridge.mobile_companion("status")["pairing_ready"] is True


def test_qr_payload_requires_an_active_private_bridge(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge, "_STATE_FILE", tmp_path / "mobile.json")
    bridge._stop()
    bridge.mobile_companion("prepare", confirmed=True)
    denied = bridge.mobile_companion("qr")
    assert denied["ok"] is False

    monkeypatch.setattr(bridge, "_SERVER", object())
    monkeypatch.setattr(bridge, "_BIND_ENDPOINT", "http://192.168.1.20:8791")
    ready = bridge.mobile_companion("qr")
    assert ready["ok"] is True
    assert ready["payload"]["endpoint"] == "http://192.168.1.20:8791"
    assert ready["payload"]["deviceName"]
    assert len(ready["payload"]["token"]) >= 24


def test_pairing_test_uses_the_local_token(monkeypatch, tmp_path):
    monkeypatch.setattr(bridge, "_STATE_FILE", tmp_path / "mobile.json")
    bridge._stop()
    bridge.mobile_companion("prepare", confirmed=True)
    monkeypatch.setattr(bridge, "_SERVER", object())
    monkeypatch.setattr(bridge, "_BIND_ENDPOINT", "http://192.168.1.20:8791")
    captured = {}

    class FakeResponse:
        status = 200

        def read(self, _limit):
            return b'{"connected": true}'

    class FakeConnection:
        def __init__(self, host, port, timeout):
            captured.update({"host": host, "port": port, "timeout": timeout})

        def request(self, method, path, headers):
            captured.update({"method": method, "path": path, "headers": headers})

        def getresponse(self):
            return FakeResponse()

        def close(self):
            captured["closed"] = True

    monkeypatch.setattr(bridge, "HTTPConnection", FakeConnection)
    outcome = bridge.mobile_companion("test")
    assert outcome["ok"] is True
    assert captured["method"] == "GET"
    assert captured["path"] == "/v1/status"
    assert len(captured["headers"]["X-Rafael-Token"]) >= 24
    assert captured["closed"] is True


def test_public_and_loopback_hosts_are_blocked():
    for host in ("8.8.8.8", "127.0.0.1", "0.0.0.0", "example.com"):
        try:
            bridge._validate_private_host(host)
        except ValueError:
            continue
        raise AssertionError(f"{host} deveria ser bloqueado")
    assert bridge._validate_private_host("192.168.1.20") == "192.168.1.20"


def test_remote_commands_are_readonly_and_allowlisted(monkeypatch):
    captured = {}

    def fake_center(**kwargs):
        captured.update(kwargs)
        return {"ok": True, "kind": kwargs["action"]}

    import actions.local_operations_center as center

    monkeypatch.setattr(center, "local_operations_center", fake_center)
    accepted = bridge._run_safe_command("desempenho")
    assert accepted["accepted"] is True
    assert captured["action"] == "performance"
    assert bridge._run_safe_command("desligar o computador")["accepted"] is False
