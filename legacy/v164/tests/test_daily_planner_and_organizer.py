from __future__ import annotations

import json
from pathlib import Path


def test_daily_planner_add_complete_and_delete_confirmation(tmp_path, monkeypatch):
    from actions import daily_planner as module
    state = tmp_path / "daily.json"
    monkeypatch.setattr(module, "_STATE", state)
    created = module.daily_planner({"action": "add_task", "title": "Estudar Python", "context": "study", "due": "2099-01-01", "duration_minutes": 30})
    assert created["ok"] is True
    task_id = created["task"]["id"]
    listed = module.daily_planner({"action": "list_tasks", "context": "study"})
    assert listed["tasks"][0]["title"] == "Estudar Python"
    assert module.daily_planner({"action": "remove_task", "task_id": task_id})["requires_confirmation"] is True
    assert module.daily_planner({"action": "complete_task", "task_id": task_id})["ok"] is True


def test_daily_planner_workflow_is_preview(tmp_path, monkeypatch):
    from actions import daily_planner as module
    monkeypatch.setattr(module, "_STATE", tmp_path / "daily.json")
    result = module.daily_planner({"action": "prepare_study_day", "goal": "Revisar álgebra"})
    assert result["ok"] is True
    assert result["preview_only"] is True
    assert not (tmp_path / "daily.json").exists()


def test_project_organizer_preview_then_confirm(tmp_path):
    from actions.project_organizer import project_organizer
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    preview = project_organizer({"action": "organize_preview", "path": str(tmp_path)})
    assert preview["ok"] is True
    assert preview["preview_only"] is True
    result = project_organizer({"action": "organize", "path": str(tmp_path)})
    assert result["requires_confirmation"] is True
    applied = project_organizer({"action": "organize", "path": str(tmp_path), "confirmed": True})
    assert applied["ok"] is True
    assert (tmp_path / "txt" / "a.txt").exists()


def test_project_organizer_excludes_secrets_from_backup(tmp_path):
    from actions.project_organizer import project_organizer
    (tmp_path / "safe.txt").write_text("safe", encoding="utf-8")
    (tmp_path / ".env").write_text("SECRET=x", encoding="utf-8")
    output = tmp_path / "backup.zip"
    result = project_organizer({"action": "backup", "path": str(tmp_path), "output_path": str(output), "confirmed": True})
    assert result["ok"] is True
    import zipfile
    with zipfile.ZipFile(output) as archive:
        assert "safe.txt" in archive.namelist()
        assert ".env" not in archive.namelist()
