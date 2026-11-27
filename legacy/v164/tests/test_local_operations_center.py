from pathlib import Path

from actions import local_operations_center as center


def test_overview_is_local_and_does_not_start_workers(monkeypatch):
    monkeypatch.setattr(center, "get_system_status", lambda: {"cpu_percent": 12.0})
    monkeypatch.setattr(center, "network_snapshot", lambda: {"ok": True, "interfaces": ["Wi-Fi"]})
    monkeypatch.setattr(center, "sentinel_status", lambda: {"enabled": False, "running": False})
    monkeypatch.setattr(center, "media_focus", lambda *_args, **_kwargs: {"ok": True, "media_focus_enabled": False})

    result = center.local_operations_center("overview")

    assert result["ok"] is True
    assert result["workers_started"] is False
    assert result["sentinel"]["running"] is False


def test_performance_is_bounded(monkeypatch):
    received = {}
    monkeypatch.setattr(center, "get_resource_monitor", lambda action, interval_seconds, samples: received.update({"action": action, "samples": samples}) or {"ok": True})

    assert center.local_operations_center("performance", samples=99)["ok"] is True
    assert received == {"action": "sample", "samples": 5}


def test_network_and_alerts_are_read_only(monkeypatch):
    monkeypatch.setattr(center, "network_snapshot", lambda: {"ok": True, "gateway": "192.168.1.1"})
    monkeypatch.setattr(center, "recent_alerts", lambda limit: {"ok": True, "events": [], "limit": limit})

    assert center.local_operations_center("network")["gateway"] == "192.168.1.1"
    assert center.local_operations_center("alerts")["events"] == []


def test_focus_preserves_confirmation_gate(monkeypatch):
    monkeypatch.setattr(center, "media_focus", lambda action, confirmed: {"ok": confirmed, "action": action, "confirmed": confirmed})

    result = center.local_operations_center("focus", focus_action="start", confirmed=False)

    assert result == {"ok": False, "action": "start", "confirmed": False}


def test_ocr_requires_explicit_existing_file(monkeypatch, tmp_path: Path):
    assert center.local_operations_center("ocr", file_path=str(tmp_path / "missing.png"))["ok"] is False

    image = tmp_path / "selected.png"
    image.write_bytes(b"placeholder")
    received = {}
    monkeypatch.setattr(center, "file_processor", lambda params: received.update(params) or "texto local")

    result = center.local_operations_center("ocr", file_path=str(image))

    assert result["ok"] is True
    assert result["retained"] is False
    assert received["action"] == "ocr"
    assert received["file_path"] == str(image)


def test_privacy_contract_rejects_background_capture():
    result = center.local_operations_center("privacy")

    assert result["workers_started"] is False
    assert all(value is False for value in result["captures"].values())
