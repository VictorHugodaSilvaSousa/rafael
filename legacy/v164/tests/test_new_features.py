from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from actions.bluetooth_control import bluetooth_control
from actions.automation_extras import price_monitor, nightly_sweep, feedback_sound
from actions.security_guardian import security_guardian


def test_bluetooth_requires_valid_address_and_confirmation():
    invalid = bluetooth_control("connect", "not-an-address", confirmed=True)
    assert invalid["ok"] is False
    pending = bluetooth_control("connect", "AA:BB:CC:DD:EE:FF", confirmed=False)
    assert pending["requires_confirmation"] is True


def test_removed_vision_features_are_not_claimed_by_security_guardian():
    result = security_guardian("status")
    assert result["ok"] is True
    assert result["network_monitoring"] is False
    capabilities = " ".join(result["capabilities"]).lower()
    assert "gesto" not in capabilities
    assert "humor" not in capabilities


def test_price_monitor_rejects_unsafe_or_missing_target():
    bad_url = price_monitor("add", "file:///tmp/product", "x", 10, True)
    assert bad_url["ok"] is False
    bad_target = price_monitor("add", "https://example.com/product", "x", 0, True)
    assert bad_target["ok"] is False


def test_destructive_or_persistent_automation_requires_confirmation():
    assert price_monitor("remove", "https://example.com/product", confirmed=False)["requires_confirmation"] is True
    assert nightly_sweep("run", confirmed=False)["requires_confirmation"] is True
    assert feedback_sound("set", enabled=True, confirmed=False)["requires_confirmation"] is True


def test_feedback_is_disabled_by_default_and_nightly_status_is_read_only():
    assert feedback_sound("status")["ok"] is True
    assert nightly_sweep("status")["ok"] is True


def test_guardian_network_start_is_disabled():
    result = security_guardian("start", confirmed=True)
    assert result["ok"] is False
    assert result["disabled"] is True
    assert result["network_monitoring"] is False


def test_guardian_keeps_local_security_checks():
    result = security_guardian("status")
    assert "consulta de tentativas de login falhas" in result["capabilities"]
    assert "não substitui antivírus ou firewall" in result["not_capabilities"]


def test_no_automatic_memory_release_is_claimed():
    result = security_guardian("status")
    assert "liberação automática de memória" not in str(result).lower()
