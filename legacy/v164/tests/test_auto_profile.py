from core import auto_profile


def test_choose_profile_uses_conservative_hardware_thresholds():
    assert auto_profile.choose_profile({"logical_cpus": 2, "ram_gb": 16, "memory_percent": 20}) == "ultra_lite"
    assert auto_profile.choose_profile({"logical_cpus": 4, "ram_gb": 8, "memory_percent": 20}) == "lite"
    assert auto_profile.choose_profile({"logical_cpus": 8, "ram_gb": 16, "memory_percent": 20}) == "balanced"


def test_auto_profile_disables_workers_only_under_critical_memory():
    performance = {
        "profile": "auto",
        "auto_detect": True,
        "background_workers": {
            "dashboard": True,
            "resource_monitor": True,
            "light_automations": False,
        },
    }
    original = auto_profile.detect_hardware
    try:
        auto_profile.detect_hardware = lambda: {
            "platform": "windows",
            "logical_cpus": 4,
            "ram_gb": 8,
            "memory_percent": 92.0,
            "battery_percent": None,
            "battery_plugged": None,
        }
        resolved = auto_profile.resolve_performance(performance)
    finally:
        auto_profile.detect_hardware = original

    assert resolved["profile"] == "ultra_lite"
    assert resolved["auto_memory_guard"] is True
    assert resolved["background_workers"]["dashboard"] is False
    assert resolved["background_workers"]["resource_monitor"] is False


def test_explicit_full_profile_is_not_downgraded_when_auto_is_disabled():
    resolved = auto_profile.resolve_performance({
        "profile": "full",
        "auto_detect": False,
        "auto_tune": False,
    })
    assert resolved["profile"] == "full"
    assert resolved["auto_detect"] is False


def test_auto_profile_does_not_persist_configuration(monkeypatch):
    writes = []
    monkeypatch.setattr(auto_profile, "detect_hardware", lambda: {
        "platform": "windows",
        "logical_cpus": 8,
        "ram_gb": 16,
        "memory_percent": 30.0,
        "battery_percent": None,
        "battery_plugged": None,
    })
    monkeypatch.setattr(auto_profile, "open", lambda *args, **kwargs: writes.append(args)) if hasattr(auto_profile, "open") else None
    resolved = auto_profile.resolve_performance({"profile": "auto", "auto_detect": True})
    assert resolved["profile"] == "balanced"
    assert "persist_auto_tuning" not in resolved or resolved.get("persist_auto_tuning") is False
    assert writes == []


def test_environment_override_can_force_auto_without_writing_json(monkeypatch):
    monkeypatch.setenv("RAFAEL_PROFILE_OVERRIDE", "auto")
    monkeypatch.setattr(auto_profile, "detect_hardware", lambda: {
        "platform": "windows",
        "logical_cpus": 2,
        "ram_gb": 4.0,
        "memory_percent": 40.0,
        "battery_percent": None,
        "battery_plugged": None,
    })

    resolved = auto_profile.resolve_performance({"profile": "full", "auto_detect": False})

    assert resolved["profile"] == "ultra_lite"
    assert resolved["auto_detect"] is True
