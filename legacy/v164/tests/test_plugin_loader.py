import os
import platform
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import actions.plugin_loader as loader


def test_status_is_safe():
    result = loader.control("status")
    assert result["ok"] is True
    assert "schedule_available" in result


def test_start_requires_confirmation():
    result = loader.control("start", confirmed=False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True


def test_resource_check_dispatches_after_streak(monkeypatch):
    events = []
    monkeypatch.setattr(loader, "_wake", lambda event, payload: events.append((event, payload)) or {"ok": True})
    monkeypatch.setattr(loader.psutil, "cpu_percent", lambda interval=None: 99.0)
    class Mem:
        percent = 99.0
    monkeypatch.setattr(loader.psutil, "virtual_memory", lambda: Mem())
    class Disk:
        percent = 95.0
    monkeypatch.setattr(loader.psutil, "disk_usage", lambda path: Disk())
    loader._STATE["resource_streak"] = 0
    loader._STATE["last_resource_alert"] = 0.0
    loader._check_resources({"cpu": 80, "memory": 80, "disk": 90, "resource_streak": 2})
    assert not events
    loader._check_resources({"cpu": 80, "memory": 80, "disk": 90, "resource_streak": 2})
    assert events and events[-1][0] == "resourceAnomaly"


def test_windows_log_reader_is_bounded(monkeypatch):
    monkeypatch.setattr(loader, "platform", platform)
    if platform.system() != "Windows":
        assert loader._windows_event_poll() == []
