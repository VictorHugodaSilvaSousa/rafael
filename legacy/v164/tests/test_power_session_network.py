from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from actions.power_monitor import monitor
from actions.session_continuity import continuity
from actions.audio_routing import audio_route


def test_power_worker_and_shutdown_require_confirmation():
    assert monitor("start", confirmed=False)["requires_confirmation"] is True
    assert monitor("safe_shutdown", confirmed=False)["requires_confirmation"] is True
    assert "ok" in monitor("status")


def test_session_export_and_import_require_confirmation(tmp_path):
    bundle = tmp_path / "session.json"
    pending = continuity("export", str(bundle), ["https://example.com"], False)
    assert pending["requires_confirmation"] is True
    exported = continuity("export", str(bundle), ["https://example.com", "file:///unsafe"], True)
    assert exported["ok"] is True
    payload = json.loads(bundle.read_text(encoding="utf-8"))
    assert payload["urls"] == ["https://example.com"]
    imported = continuity("import", str(bundle), confirmed=True)
    assert imported["ok"] is True


def test_audio_changes_require_confirmation():
    result = audio_route("map_room", "Speaker", "quarto", False)
    assert result["requires_confirmation"] is True


def test_network_monitoring_is_disabled_in_security_guardian():
    from actions.security_guardian import security_guardian
    result = security_guardian("status")
    assert result["network_monitoring"] is False
    assert security_guardian("start", confirmed=True)["disabled"] is True
