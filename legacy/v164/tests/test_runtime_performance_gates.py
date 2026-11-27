from config_helpers import point_config
import json
import os


def _write_config(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_runtime_options_disable_optional_workers_by_default(tmp_path, monkeypatch):
    import main

    config = tmp_path / "api_keys.json"
    _write_config(config, {"performance": {"profile": "lite", "ultra_lite": False}})
    point_config(monkeypatch, config)
    monkeypatch.setattr("core.live_runtime_config._CONFIG_SNAPSHOT", {"mtime_ns": None, "data": {}})

    options = main._runtime_options()

    assert options["profile"] == "lite"
    assert options["dashboard"] is False
    assert options["resource_monitor"] is False
    assert options["light_automations"] is False
    assert options["topic_monitor"] is False
    assert options["proactive"] is False
    assert options["essential_mode"] is True


def test_runtime_options_allow_explicit_workers_and_ultra_lite(tmp_path, monkeypatch):
    import main

    config = tmp_path / "api_keys.json"
    _write_config(config, {
        "performance": {
            "profile": "lite",
            "ultra_lite": True,
            "background_workers": {
                "dashboard": True,
                "resource_monitor": True,
                "light_automations": True,
                "topic_monitor": True,
                "proactive": True,
            },
        }
    })
    point_config(monkeypatch, config)
    monkeypatch.setattr("core.live_runtime_config._CONFIG_SNAPSHOT", {"mtime_ns": None, "data": {}})

    options = main._runtime_options()

    assert options["ultra_lite"] is True
    assert all(options[name] is True for name in (
        "dashboard", "resource_monitor", "light_automations", "topic_monitor", "proactive"
    ))
    assert options["essential_mode"] is True


def test_runtime_options_allow_explicit_nonessential_mode(tmp_path, monkeypatch):
    import main

    config = tmp_path / "api_keys.json"
    _write_config(config, {"performance": {"essential_mode": False}})
    point_config(monkeypatch, config)
    monkeypatch.setattr("core.live_runtime_config._CONFIG_SNAPSHOT", {"mtime_ns": None, "data": {}})

    assert main._runtime_options()["essential_mode"] is False


def test_runtime_config_cache_refreshes_after_file_change(tmp_path, monkeypatch):
    import main

    config = tmp_path / "api_keys.json"
    _write_config(config, {"performance": {"profile": "lite"}})
    point_config(monkeypatch, config)
    monkeypatch.setattr("core.live_runtime_config._CONFIG_SNAPSHOT", {"mtime_ns": None, "data": {}})

    assert main._runtime_options()["profile"] == "lite"
    _write_config(config, {"performance": {"profile": "full"}})
    os.utime(config, ns=(2_000_000_000, 2_000_000_000))

    assert main._runtime_options()["profile"] == "full"


def test_runtime_options_auto_detects_profile_and_exposes_limits(tmp_path, monkeypatch):
    import main

    config = tmp_path / "api_keys.json"
    _write_config(config, {"performance": {"profile": "auto", "auto_detect": True}})
    point_config(monkeypatch, config)
    monkeypatch.setattr("core.live_runtime_config._CONFIG_SNAPSHOT", {"mtime_ns": None, "data": {}})
    monkeypatch.setattr("core.live_runtime_config.resolve_performance", lambda performance: {
        **performance,
        "profile": "ultra_lite",
        "auto_detect": True,
        "auto_tune": True,
        "auto_memory_guard": False,
        "hardware_snapshot": {"logical_cpus": 2, "ram_gb": 4.0, "memory_percent": 40.0},
        "animation_interval_ms": 280,
        "metric_interval_ms": 30000,
    })

    options = main._runtime_options()

    assert options["profile"] == "ultra_lite"
    assert options["auto_detect"] is True
    assert options["auto_tune"] is True
    assert options["animation_interval_ms"] == 280
    assert options["metric_interval_ms"] == 30000


def test_runtime_options_keep_manual_profile_when_auto_is_disabled(tmp_path, monkeypatch):
    import main

    config = tmp_path / "api_keys.json"
    _write_config(config, {"performance": {"profile": "full", "auto_detect": False}})
    point_config(monkeypatch, config)
    monkeypatch.setattr("core.live_runtime_config._CONFIG_SNAPSHOT", {"mtime_ns": None, "data": {}})

    options = main._runtime_options()

    assert options["profile"] == "full"
    assert options["auto_detect"] is False
