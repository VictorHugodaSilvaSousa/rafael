import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from actions import security_sentinel


def test_webcam_requires_confirmation():
    result = security_sentinel.webcam_sentinel("start", confirmed=False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True


def test_webcam_status_does_not_start_camera(monkeypatch):
    called = []
    monkeypatch.setattr(security_sentinel.cv2, "VideoCapture", lambda *_: called.append(True)) if security_sentinel.cv2 else None
    result = security_sentinel.webcam_sentinel("status")
    assert result["ok"] is True
    assert called == []


def test_webcam_start_reports_missing_opencv_without_worker(monkeypatch):
    monkeypatch.setattr(security_sentinel, "cv2", None)
    result = security_sentinel.webcam_sentinel("start", confirmed=True)
    assert result["ok"] is False
    assert result["running"] is False
    assert "OpenCV" in result["message"]
    assert not (security_sentinel._WORKERS.get("webcam") and security_sentinel._WORKERS["webcam"].is_alive())


def test_webcam_start_has_a_bounded_duration(monkeypatch):
    monkeypatch.setattr(security_sentinel, "_capture_motion", lambda *_args, **_kwargs: {"ok": True})
    started = {}

    def fake_start(name, target, args):
        started.update(name=name, target=target, args=args)
        return {"ok": True, "running": True, "monitor": name}

    monkeypatch.setattr(security_sentinel, "_start_worker", fake_start)
    result = security_sentinel.webcam_sentinel("start", confirmed=True, duration_minutes=10)
    assert result["ok"] is True
    assert result["duration_minutes"] == 10
    assert started["args"][-1] == 600.0


def test_webcam_rejects_unbounded_duration(monkeypatch):
    monkeypatch.setattr(security_sentinel, "_capture_motion", lambda *_args, **_kwargs: {"ok": True})
    result = security_sentinel.webcam_sentinel("start", confirmed=True, duration_minutes=61)
    assert result["ok"] is False
    assert "1 e 60" in result["message"]


def test_auto_lock_requires_confirmation():
    result = security_sentinel.auto_lock_check("AA:BB:CC:DD:EE:FF", confirmed=False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True


def test_invalid_bluetooth_address_is_rejected():
    result = security_sentinel.proximity_check("not-an-address")
    assert result["ok"] is False
    assert result["supported"] is False


def test_face_presence_is_advisory(monkeypatch):
    monkeypatch.setattr(security_sentinel, "recognize_camera", None, raising=False)
    result = security_sentinel.face_presence(0)
    assert result["advisory_only"] is True


def test_login_alert_requires_confirmation():
    result = security_sentinel.login_alert(False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True
