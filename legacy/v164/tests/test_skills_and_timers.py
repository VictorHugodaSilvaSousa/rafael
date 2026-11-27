from __future__ import annotations

import time


def test_skill_registry_requires_confirmation_and_validates_steps(tmp_path, monkeypatch):
    from actions import skill_registry

    monkeypatch.setattr(skill_registry, "SKILLS_DIR", tmp_path)
    denied = skill_registry.create_skill(
        "pausa", "", ["me lembre"], [{"action": "notify", "text": "Pausa"}], False
    )
    assert denied["ok"] is False
    created = skill_registry.create_skill(
        "pausa", "Pausa curta", ["me lembre"], [{"action": "notify", "text": "Pausa"}], True
    )
    assert created["ok"] is True
    assert skill_registry.run_skill("pausa")["steps"] == [{"action": "notify", "text": "Pausa"}]
    invalid = skill_registry.create_skill(
        "perigosa", "", [], [{"action": "exec", "code": "os.system('whoami')"}], True
    )
    assert invalid["ok"] is False


def test_skill_registry_does_not_accept_embedded_url_credentials(tmp_path, monkeypatch):
    from actions import skill_registry

    monkeypatch.setattr(skill_registry, "SKILLS_DIR", tmp_path)
    result = skill_registry.create_skill(
        "url", "", [], [{"action": "open_url", "url": "https://user:pass@example.com"}], True
    )
    assert result["ok"] is False


def test_light_timer_can_be_cancelled():
    from actions.light_timer import cancel_timer, list_timers, schedule_timer

    fired = []
    result = schedule_timer(1, "não deve tocar", fired.append)
    assert result["ok"] is True
    assert result["timer_id"] in list_timers()["timers"]
    assert cancel_timer(result["timer_id"])["ok"] is True
    time.sleep(0.05)
    assert fired == []


def test_open_url_validates_before_browser(monkeypatch):
    from actions import quick_actions

    opened = []
    monkeypatch.setattr(quick_actions.webbrowser, "open", lambda url, new=2: opened.append(url) or True)
    assert quick_actions.open_url("javascript:alert(1)")["ok"] is False
    assert quick_actions.open_url("https://example.com")["ok"] is True
    assert opened == ["https://example.com"]


def test_skill_registry_repairs_blank_google_search_to_homepage(tmp_path, monkeypatch):
    from actions import skill_registry

    monkeypatch.setattr(skill_registry, "SKILLS_DIR", tmp_path)
    created = skill_registry.create_skill(
        "entrar-google", "Abrir o Google", ["entrar no Google"],
        [{"action": "search", "target": "google"}], True
    )
    assert created["ok"] is True
    assert created["skill"]["steps"] == [{"action": "open_url", "url": "https://www.google.com"}]


def test_skill_registry_accepts_safe_google_alias(tmp_path, monkeypatch):
    from actions import skill_registry

    monkeypatch.setattr(skill_registry, "SKILLS_DIR", tmp_path)
    created = skill_registry.create_skill(
        "google-home", "", [], [{"action": "open_url", "url": "google"}], True
    )
    assert created["ok"] is True
    assert created["skill"]["steps"][0]["url"] == "https://www.google.com"


def test_face_registry_reports_incomplete_opencv(monkeypatch):
    from actions import face_registry

    monkeypatch.setattr(face_registry, "cv2", type("BrokenCV2", (), {})())
    monkeypatch.setattr(face_registry, "CASCADE_PATH", "")
    try:
        face_registry._require_cv2()
    except RuntimeError as exc:
        assert "OpenCV" in str(exc)
        assert "CascadeClassifier" in str(exc)
    else:
        raise AssertionError("OpenCV incompleto deveria gerar erro acionável")
