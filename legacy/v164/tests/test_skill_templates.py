from __future__ import annotations

from pathlib import Path


def _setup(monkeypatch, tmp_path):
    from actions import skill_registry
    monkeypatch.setattr(skill_registry, "SKILLS_DIR", tmp_path / "skills")
    return skill_registry


def test_templates_create_without_executable_code(monkeypatch, tmp_path):
    skills = _setup(monkeypatch, tmp_path)
    result = skills.create_template("code_quality_sentinel", confirmed=True)
    assert result["ok"] is True
    data = (tmp_path / "skills" / "code_quality_sentinel.json").read_text(encoding="utf-8")
    assert "subprocess" not in data
    assert '"action": "event"' in data


def test_event_dispatch_uses_allowlisted_handler(monkeypatch, tmp_path):
    skills = _setup(monkeypatch, tmp_path)
    skills.create_template("failure_followup_agent", confirmed=True)
    result = skills.dispatch_event("testFailure", {"command": "pytest", "error": "ValueError: broken"})
    assert result["ok"] is True
    assert result["matched"][0]["handler"] == "failure_followup_agent"


def test_unknown_event_handler_is_rejected(monkeypatch, tmp_path):
    skills = _setup(monkeypatch, tmp_path)
    result = skills.create_skill(
        "unsafe_skill", "x", ["x"],
        [{"action": "event", "event": "manual", "handler": "os_system"}],
        confirmed=True,
    )
    assert result["ok"] is False
