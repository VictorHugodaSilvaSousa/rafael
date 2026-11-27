import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from actions import email_digest, home_assistant, morning_mode, security_actions


def test_email_digest_disabled_is_safe(monkeypatch):
    monkeypatch.setattr(email_digest, "load_api_keys", lambda: {"email": {"enabled": False}})
    result = email_digest.unread_email_subjects()
    assert result["ok"] is False
    assert result["configured"] is False


def test_home_assistant_requires_confirmation(monkeypatch):
    result = home_assistant.home_assistant_http("light", "turn_on", "light.office", confirmed=False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True


def test_home_assistant_rejects_public_host(monkeypatch):
    monkeypatch.setattr(home_assistant, "load_api_keys", lambda: {
        "home_assistant_http": {"url": "http://example.com:8123", "token": "secret"}
    })
    result = home_assistant.home_assistant_http("light", "turn_on", "light.office", confirmed=True)
    assert result["ok"] is False
    assert "local" in result["message"]


def test_secure_leave_requires_confirmation():
    result = security_actions.secure_leave(False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True


def test_morning_mode_only_opens_http_urls(monkeypatch, tmp_path):
    opened = []
    monkeypatch.setattr(morning_mode, "load_api_keys", lambda: {
        "morning_work_urls": ["https://calendar.google.com", "file:///etc/passwd", "javascript:bad"],
        "email": {"enabled": False},
        "calendar_ics_path": str(tmp_path / "none.ics"),
    })
    monkeypatch.setattr(morning_mode, "unread_email_subjects", lambda n: {"ok": True, "count": 0, "subjects": []})
    monkeypatch.setattr(morning_mode.webbrowser, "open_new_tab", lambda url: opened.append(url) or True)
    result = morning_mode.morning_mode()
    assert result["ok"] is True
    assert opened == ["https://calendar.google.com"]
