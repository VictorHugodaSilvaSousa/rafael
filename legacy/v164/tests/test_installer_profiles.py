from core import installer


def _fake_missing(_module):
    return False


def test_core_package_map_is_truly_lite():
    packages = {package for _module, package in installer._CORE}
    expected = {"PyQt6", "sounddevice", "google-genai>=2.22.0,<2.23", "pillow", "requests", "psutil", "numpy"}
    assert expected <= packages
    assert "pandas" not in packages
    assert "opencv-python" not in packages
    assert "playwright" not in packages

def test_lite_profile_does_not_install_vision_or_playwright(monkeypatch):
    installed = []
    monkeypatch.setattr(installer, "_available", _fake_missing)
    monkeypatch.setattr(installer, "_pip", lambda package, log=None: installed.append(package) or True)
    monkeypatch.setattr(installer.platform, "system", lambda: "Linux")
    installer.install_for_config({"profile": "lite", "stt_engine": "", "tts_engine": "", "browser_enabled": False})
    assert "opencv-python" not in installed
    assert "playwright" not in installed
    assert "pygetwindow" not in installed
    assert "mediapipe" not in installed


def test_full_profile_includes_vision_packages(monkeypatch):
    installed = []
    monkeypatch.setattr(installer, "_available", _fake_missing)
    monkeypatch.setattr(installer, "_pip", lambda package, log=None: installed.append(package) or True)
    monkeypatch.setattr(installer.platform, "system", lambda: "Linux")
    installer.install_for_config({"profile": "full", "stt_engine": "", "tts_engine": ""})
    assert "opencv-python" in installed
    assert "pygetwindow" in installed
    assert "mediapipe" in installed


def test_playwright_browser_download_is_opt_in(monkeypatch):
    installed = []
    calls = []
    available = set()

    def fake_available(module):
        return module in available

    def fake_pip(package, log=None):
        installed.append(package)
        if package == "playwright":
            available.add("playwright")
        return True

    monkeypatch.setattr(installer, "_available", fake_available)
    monkeypatch.setattr(installer, "_pip", fake_pip)
    monkeypatch.setattr(installer.platform, "system", lambda: "Linux")
    monkeypatch.setattr(installer.subprocess, "run", lambda *args, **kwargs: calls.append(args[0]) or type("R", (), {"returncode": 0})())
    installer.install_for_config({"profile": "lite", "browser_enabled": False, "stt_engine": "", "tts_engine": ""})
    assert "playwright" not in installed
    assert not any("playwright" in str(call) for call in calls)

    installed.clear()
    calls.clear()
    installer.install_for_config({"profile": "lite", "browser_enabled": True, "stt_engine": "", "tts_engine": ""})
    assert installed.count("playwright") == 1
    assert any("playwright" in str(call) for call in calls)
