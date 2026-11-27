from pathlib import Path

from actions import dev_agent


def test_dev_agent_dry_run_requires_confirmation(monkeypatch, tmp_path):
    monkeypatch.setattr(dev_agent, "PROJECTS_DIR", tmp_path)
    monkeypatch.setattr(
        dev_agent,
        "_plan_project",
        lambda description, language: {
            "project_name": "safe_demo",
            "files": [{"path": "main.py"}, {"path": "README.md"}],
            "entry_point": "main.py",
            "run_command": "python main.py",
            "dependencies": [],
        },
    )

    result = dev_agent.dev_agent({"description": "criar uma demonstração"})
    assert "nada foi gravado" in result
    assert "Confirme explicitamente" in result
    assert not (tmp_path / "safe_demo").exists()


def test_dev_agent_runner_allowlist_rejects_shell():
    try:
        dev_agent._safe_run_parts("bash main.py")
    except ValueError as exc:
        assert "Runner not allowed" in str(exc)
    else:
        raise AssertionError("unsafe runner was accepted")


def test_dev_agent_project_path_rejects_traversal(tmp_path):
    try:
        dev_agent._safe_project_path(tmp_path, "../outside.py")
    except ValueError as exc:
        assert "Unsafe project path" in str(exc)
    else:
        raise AssertionError("path traversal was accepted")
