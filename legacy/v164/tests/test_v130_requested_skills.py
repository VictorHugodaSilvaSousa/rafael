from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from actions.skill_registry import list_enabled_skills
from actions.advanced_capabilities import advanced_operation
from actions.skill_runtime import _HANDLERS


def test_requested_skills_registered_and_routable():
    requested = {
        'peripheral_health_ping', 'web_bridge_navigator', 'background_cron_engine',
        'swarm_specialist_orchestrator', 'semantic_memory_vault', 'offline_agent_core',
        'autonomous_script_executor', 'thermal_governor_active'
    }
    registered = {item['name'] for item in list_enabled_skills()}
    assert requested.issubset(registered)
    assert requested.issubset(_HANDLERS)


def test_skill_files_exist():
    base = ROOT / 'memory' / 'skills'
    requested = {
        'peripheral_health_ping', 'web_bridge_navigator', 'background_cron_engine',
        'swarm_specialist_orchestrator', 'semantic_memory_vault', 'offline_agent_core',
        'autonomous_script_executor', 'thermal_governor_active'
    }
    for name in requested:
        path = base / f'{name}.json'
        assert path.is_file()
        data = json.loads(path.read_text(encoding='utf-8'))
        assert data.get('name') == name
        assert data.get('enabled', True) is True


def test_peripheral_health_safe_without_optional_hardware():
    result = advanced_operation('peripheral_health', ports=[], camera_indices=[])
    assert result.get('ok') is True


def test_offline_status_is_read_only():
    result = advanced_operation('offline')
    assert result.get('ok') is True
    assert result.get('audio_changed') is False
    assert result.get('microphone_changed') is False
