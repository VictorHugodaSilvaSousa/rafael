from pathlib import Path

from actions.app_builder import app_builder


def test_lists_lightweight_templates():
    result = app_builder({"action": "templates"})
    assert result["ok"] is True
    assert "python_cli" in result["templates"]
    assert "web_static" in result["templates"]
    assert "web_app" in result["templates"]
    assert "web_pwa" in result["templates"]


def test_plan_is_read_only_and_has_no_dependencies(tmp_path):
    result = app_builder({
        "action": "plan",
        "project_name": "agenda_leve",
        "template": "python",
        "description": "Uma agenda local",
        "root_path": str(tmp_path),
    })
    assert result["ok"] is False
    assert "Desktop/RafaelProjects" in result["error"]


def test_plan_uses_default_output_and_does_not_create_files(monkeypatch, tmp_path):
    monkeypatch.setattr("actions.app_builder.PROJECTS_DIR", tmp_path)
    result = app_builder({
        "action": "plan",
        "project_name": "agenda_leve",
        "template": "python",
        "description": "Uma agenda local",
    })
    assert result["ok"] is True
    assert result["dependencies"] == []
    assert result["runs_automatically"] is False
    assert not (tmp_path / "agenda_leve").exists()


def test_create_requires_confirmation(monkeypatch, tmp_path):
    monkeypatch.setattr("actions.app_builder.PROJECTS_DIR", tmp_path)
    result = app_builder({
        "action": "create",
        "project_name": "agenda_leve",
        "template": "python_cli",
        "description": "Uma agenda local",
    })
    assert result["requires_confirmation"] is True
    assert not (tmp_path / "agenda_leve").exists()


def test_create_python_cli_writes_small_project_without_running(monkeypatch, tmp_path):
    monkeypatch.setattr("actions.app_builder.PROJECTS_DIR", tmp_path)
    result = app_builder({
        "action": "create",
        "project_name": "agenda_leve",
        "template": "python_cli",
        "description": "Uma agenda local",
        "confirmed": True,
    })
    destination = tmp_path / "agenda_leve"
    assert result["created"] is True
    assert (destination / "main.py").exists()
    assert (destination / "README.md").exists()
    assert result["install_automatically"] is False
    assert "executar" in result["message"]
    assert (destination / "main.py").read_text(encoding="utf-8").count("if __name__") == 1


def test_create_web_app_writes_local_storage_project_without_running(monkeypatch, tmp_path):
    monkeypatch.setattr("actions.app_builder.PROJECTS_DIR", tmp_path)
    result = app_builder({
        "action": "create",
        "project_name": "lista_web",
        "template": "webapp",
        "description": "Lista local",
        "confirmed": True,
    })
    destination = tmp_path / "lista_web"
    assert result["created"] is True
    assert (destination / "index.html").exists()
    assert (destination / "app.js").exists()
    assert "localStorage" in (destination / "app.js").read_text(encoding="utf-8")
    assert result["dependencies"] == []
    assert result["install_automatically"] is False
    assert result["runs_automatically"] is False


def test_create_web_pwa_includes_manifest_and_service_worker(monkeypatch, tmp_path):
    monkeypatch.setattr("actions.app_builder.PROJECTS_DIR", tmp_path)
    result = app_builder({
        "action": "create",
        "project_name": "pwa_leve",
        "template": "pwa",
        "description": "Aplicativo instalável",
        "confirmed": True,
    })
    destination = tmp_path / "pwa_leve"
    assert result["created"] is True
    assert (destination / "manifest.webmanifest").exists()
    assert (destination / "sw.js").exists()
    assert "manifest.webmanifest" in (destination / "index.html").read_text(encoding="utf-8")
    assert "serviceWorker" in (destination / "app.js").read_text(encoding="utf-8")


def test_create_refuses_to_overwrite_existing_project(monkeypatch, tmp_path):
    monkeypatch.setattr("actions.app_builder.PROJECTS_DIR", tmp_path)
    destination = tmp_path / "agenda_leve"
    destination.mkdir()
    (destination / "important.txt").write_text("não sobrescrever", encoding="utf-8")
    result = app_builder({
        "action": "create",
        "project_name": "agenda_leve",
        "template": "web_static",
        "confirmed": True,
    })
    assert result["ok"] is False
    assert "já existe" in result["error"]
    assert (destination / "important.txt").read_text(encoding="utf-8") == "não sobrescrever"


def test_validate_reports_missing_files(monkeypatch, tmp_path):
    monkeypatch.setattr("actions.app_builder.PROJECTS_DIR", tmp_path)
    destination = tmp_path / "site_leve"
    destination.mkdir()
    (destination / "index.html").write_text("<html></html>", encoding="utf-8")
    result = app_builder({
        "action": "validate",
        "project_name": "site_leve",
        "template": "web_static",
    })
    assert result["ok"] is False
    assert "app.js" in result["missing"]


def test_rejects_path_traversal_and_unknown_template():
    traversal = app_builder({"action": "plan", "project_name": "../escape"})
    unknown = app_builder({"action": "plan", "project_name": "safe", "template": "electron"})
    assert traversal["ok"] is False
    assert unknown["ok"] is False
