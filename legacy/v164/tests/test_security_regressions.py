from pathlib import Path

import pytest

from actions.dev_agent import _safe_project_path, _safe_run_parts
from actions.system_maintenance import cleanup, scan_crash_logs


def test_generated_paths_cannot_escape_project(tmp_path: Path):
    project = tmp_path / "project"
    project.mkdir()
    assert _safe_project_path(project, "src/main.py") == project / "src" / "main.py"
    with pytest.raises(ValueError):
        _safe_project_path(project, "../outside.py")
    with pytest.raises(ValueError):
        _safe_project_path(project, str(tmp_path / "outside.py"))


def test_generated_runner_is_allowlisted():
    parts = _safe_run_parts("python main.py")
    # No Windows o runner vira sys.executable (python.exe).
    assert Path(parts[0]).stem.lower() in {"python", "python3"}
    with pytest.raises(ValueError):
        _safe_run_parts("powershell -Command whoami")


def test_cleanup_requires_known_windows_data_root(tmp_path: Path, monkeypatch):
    # O tmp_path do pytest fica dentro de %LOCALAPPDATA%\Temp, que é raiz permitida; para
    # testar a regra, as raízes passam a apontar para pastas que não contêm o alvo.
    for name in ("APPDATA", "LOCALAPPDATA", "PROGRAMDATA"):
        fake_root = tmp_path / f"fake_{name.lower()}"
        fake_root.mkdir()
        monkeypatch.setenv(name, str(fake_root))
    target = tmp_path / "important"
    target.mkdir()
    result = cleanup([str(target)], confirmed=True)
    assert result["ok"] is False
    assert target.exists()
    assert result["failed"][0]["reason"] == "unsafe_path"


def test_crash_scan_does_not_scan_current_directory_without_env(monkeypatch):
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.delenv("PROGRAMDATA", raising=False)
    result = scan_crash_logs()
    assert result["ok"] is True
    assert result["candidates"] == []


def test_media_navigation_uses_os_keys(monkeypatch):
    from actions import computer_settings

    pressed = []

    class FakePyAutoGUI:
        @staticmethod
        def press(key):
            pressed.append(key)

    monkeypatch.setattr(computer_settings, "pyautogui", FakePyAutoGUI)
    computer_settings.next_track()
    computer_settings.previous_track()
    assert pressed == ["nexttrack", "prevtrack"]


def test_focus_mode_requires_confirmation(monkeypatch):
    from actions import computer_settings

    monkeypatch.setattr(computer_settings, "_OS", "Linux")
    assert computer_settings.focus_mode(enable=True, confirmed=False)["ok"] is False
    result = computer_settings.focus_mode(enable=False, confirmed=False)
    assert result["ok"] is False
    assert "confirm" in result["error"].lower()
