from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]


def test_face_registry_reports_incomplete_cv2_with_origin_and_repair_command(monkeypatch):
    import actions.face_registry as face_registry

    broken = SimpleNamespace(__file__="C:/venv/Lib/site-packages/cv2/__init__.py")
    monkeypatch.setattr(face_registry, "cv2", broken)
    monkeypatch.setattr(face_registry, "CASCADE_PATH", "")

    with pytest.raises(RuntimeError) as error:
        face_registry._require_cv2()

    message = str(error.value)
    assert "CascadeClassifier" in message
    assert "VideoCapture" in message
    assert "C:/venv/Lib/site-packages/cv2" in message
    assert "RAFAEL_REPAIR_VISION=1" in message
    assert "cv2.py" in message


def test_installer_accepts_only_allowlisted_vision_repair(monkeypatch):
    from core import installer

    calls = []
    monkeypatch.setattr(installer, "_opencv_surface_usable", lambda: False)
    monkeypatch.setattr(installer, "_repair_opencv", lambda log=None: calls.append("repair") or True)
    result = installer.install_optional_dependency("vision_support")

    assert result["ok"] is True
    assert result["restart_required"] is True
    assert calls == ["repair"]
    assert installer.install_optional_dependency("arbitrary_package")["ok"] is False


def test_local_fallback_recognizes_camera_repair_without_changing_screen_capture_alias():
    import main

    assert main._is_vision_install_request("Rafael, instale o OpenCV da câmera")
    assert main._is_vision_install_request("repare a webcam")
    assert not main._is_vision_install_request("instale mss")
    assert main._is_screen_capture_install_request("instale ela")


def test_start_scripts_expose_explicit_camera_repair():
    batch = (ROOT / "start_mark.bat").read_text(encoding="utf-8")
    repair = (ROOT / "reparar_camera.bat").read_text(encoding="utf-8")

    assert "RAFAEL_REPAIR_VISION" in batch
    assert "opencv-python-headless" in batch
    assert "opencv-contrib-python" in batch
    assert "--no-cache-dir opencv-python" in batch
    assert "RAFAEL_REPAIR_VISION=1" in repair
    assert "audio e o microfone nao serao alterados" in repair
