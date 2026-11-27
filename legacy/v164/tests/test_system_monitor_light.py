from types import SimpleNamespace


def test_resource_snapshot_uses_non_blocking_cpu_read(monkeypatch):
    from actions import system_monitor as mod

    calls = []
    monkeypatch.setattr(mod.psutil, "cpu_percent", lambda interval=None: calls.append(interval) or 23.4)
    monkeypatch.setattr(
        mod.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(percent=41.2, used=2 * 1024**3, total=8 * 1024**3),
    )

    result = mod.get_resource_monitor("snapshot")

    assert result["ok"] is True
    assert calls == [None]
    assert result["samples"][0]["cpu_percent"] == 23.4


def test_system_status_reuses_slow_sensor_cache(monkeypatch):
    from actions import system_monitor as mod

    calls = {"temp": 0, "gpu": 0}
    monkeypatch.setattr(mod, "_SENSOR_CACHE", {"at": 0.0, "temp": -1.0, "gpu": -1.0})
    monkeypatch.setattr(mod.psutil, "cpu_percent", lambda interval=None: 12.0)
    monkeypatch.setattr(
        mod.psutil,
        "virtual_memory",
        lambda: SimpleNamespace(percent=30.0, used=1 * 1024**3, total=8 * 1024**3),
    )
    monkeypatch.setattr(mod.psutil, "boot_time", lambda: 0.0)
    monkeypatch.setattr(mod.psutil, "pids", lambda: [1, 2])

    def temp():
        calls["temp"] += 1
        return 44.0

    def gpu():
        calls["gpu"] += 1
        return 10.0

    monkeypatch.setattr(mod, "_get_cpu_temp", temp)
    monkeypatch.setattr(mod, "_get_gpu_usage", gpu)

    first = mod.get_system_status()
    second = mod.get_system_status()

    assert first["cpu_percent"] == 12.0
    assert second["gpu_percent"] == 10.0
    assert calls == {"temp": 1, "gpu": 1}
