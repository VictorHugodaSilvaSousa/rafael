from __future__ import annotations

import os
from pathlib import Path

import pytest

from actions import local_sentinel as sentinel


@pytest.fixture()
def isolated_sentinel(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    sentinel._STOP.set()
    sentinel._stop_worker()
    sentinel._STOP.clear()
    monkeypatch.setattr(sentinel, "_STATE_PATH", tmp_path / "state.json")
    monkeypatch.setattr(sentinel, "_ALERTS_PATH", tmp_path / "alerts.json")
    monkeypatch.setattr(sentinel, "_PID_PATH", tmp_path / "agent.json")
    monkeypatch.setattr(sentinel, "_WINDOW_EVENTS_WORKER", None)
    sentinel._WINDOW_EVENTS_STOP.set()
    yield tmp_path
    sentinel._STOP.set()
    sentinel._WINDOW_EVENTS_STOP.set()
    sentinel._stop_worker()
    sentinel._STOP.clear()


def test_sentinel_starts_disabled_and_has_no_active_monitors(isolated_sentinel: Path):
    status = sentinel.sentinel_status()

    assert status["ok"] is True
    assert status["enabled"] is False
    assert all(value is False for value in status["monitors"].values())
    assert status["clipboard_auto_clear"] is False


def test_persistent_monitor_changes_require_confirmation(isolated_sentinel: Path):
    outcome = sentinel.sentinel_control("enable_monitors", False, ["network"])
    start = sentinel.sentinel_control("start", False)
    interval = sentinel.sentinel_control("set_interval", False, interval_seconds=10)

    assert outcome["requires_confirmation"] is True
    assert start["requires_confirmation"] is True
    assert interval["requires_confirmation"] is True
    assert sentinel.sentinel_status()["enabled"] is False


def test_invalid_monitor_never_changes_state(isolated_sentinel: Path):
    outcome = sentinel.sentinel_control("enable_monitors", True, ["network", "not_a_monitor"])

    assert outcome["ok"] is False
    assert "inválidos" in outcome["message"]
    assert sentinel.sentinel_status()["monitors"]["network"] is False


def test_sensitive_clipboard_never_clears_without_confirmation(isolated_sentinel: Path):
    outcome = sentinel.clear_sensitive_clipboard(False)

    assert outcome["requires_confirmation"] is True
    assert sentinel.recent_alerts()["events"] == []


def test_firewall_action_validates_ip_and_needs_confirmation(isolated_sentinel: Path, monkeypatch: pytest.MonkeyPatch):
    called = False

    def should_not_run(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("netsh must not run without confirmation")

    monkeypatch.setattr(sentinel.platform, "system", lambda: "Windows")
    monkeypatch.setattr(sentinel.subprocess, "run", should_not_run)

    invalid = sentinel.network_firewall_rule("block_ip", "not-an-ip", False)
    waiting = sentinel.network_firewall_rule("block_ip", "192.168.1.24", False)

    assert invalid["ok"] is False
    assert waiting["requires_confirmation"] is True
    assert called is False


def test_process_guard_rejects_current_process_even_when_confirmed(isolated_sentinel: Path):
    outcome = sentinel.process_guard("terminate", os.getpid(), True)

    assert outcome["ok"] is False
    assert "crítico" in outcome["message"]


def test_thermal_plan_requires_confirmation_before_calling_windows(isolated_sentinel: Path, monkeypatch: pytest.MonkeyPatch):
    called = False

    def should_not_run(*_args, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("powercfg must not run without confirmation")

    monkeypatch.setattr(sentinel.platform, "system", lambda: "Windows")
    monkeypatch.setattr(sentinel.subprocess, "run", should_not_run)
    outcome = sentinel.thermal_profile("power_saver", False)

    assert outcome["requires_confirmation"] is True
    assert called is False


def test_startup_install_requires_confirmation(isolated_sentinel: Path, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(sentinel.platform, "system", lambda: "Windows")
    monkeypatch.setenv("APPDATA", str(isolated_sentinel / "appdata"))

    outcome = sentinel.sentinel_startup("install", False)

    assert outcome["requires_confirmation"] is True
    assert not (isolated_sentinel / "appdata").exists()


def test_audio_diagnostics_never_claims_recording_or_pipeline_change(isolated_sentinel: Path):
    outcome = sentinel.audio_input_diagnostics()

    assert outcome["recording"] is False
    assert outcome["loopback"] is False
    assert outcome["pipeline_changed"] is False
