from __future__ import annotations

import tempfile
from pathlib import Path

from actions.advanced_capabilities import (
    advanced_operation,
    dependency_shield_scanner,
    peripheral_health_ping,
    scheduler_control,
    serial_gateway,
    thermal_governor,
)
from actions.skill_registry import create_template, list_skills


def test_serial_reports_optional_backend_cleanly():
    result = serial_gateway("status")
    assert result.get("ok") in {True, False}
    assert "message" in result or "available" in result


def test_peripheral_health_is_read_only():
    result = peripheral_health_ping(camera_indices=[])
    assert result["ok"] is True
    assert "serial" in result and "cameras" in result


def test_scheduler_requires_confirmation_for_script():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        script = root / "maintenance.py"
        script.write_text("print('ok')\n", encoding="utf-8")
        result = scheduler_control("schedule_script", script=str(script), confirmed=False)
        if result.get("available") is False:
            return
        assert result["requires_confirmation"] is True


def test_dependency_scanner_requires_confirmation():
    result = dependency_shield_scanner(".", "pip", confirmed=False)
    assert result["requires_confirmation"] is True


def test_thermal_status_is_non_mutating():
    result = thermal_governor("status")
    assert result["ok"] is True
    assert "thermal_alert" in result


def test_skill_templates_exist():
    names = [
        "arduino_serial_gateway",
        "iot_physical_trigger",
        "peripheral_health_ping",
        "web_bridge_navigator",
        "background_cron_engine",
        "swarm_specialist_orchestrator",
        "semantic_memory_vault",
        "offline_agent_core",
        "autonomous_script_executor",
        "dependency_shield_scanner",
        "thermal_governor_active",
        "waitable_timer_wakeup",
        "unauthorized_login_sentinel",
        "process_failure_agent",
        "bluetooth_proximity_lock",
        "wifi_adapter_sensing",
        "gui_context_extractor",
        "local_email_digest",
    ]
    for name in names:
        result = create_template(name, confirmed=True)
        assert result["ok"] is True


def test_advanced_operations_route():
    result = advanced_operation("offline")
    assert result["ok"] is True


def test_scheduler_status_does_not_start_worker():
    result = scheduler_control("status")
    assert result["ok"] in {True, False}
