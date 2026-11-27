import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from actions.delivery_tracker import delivery_tracker, check_code
from actions.context_and_coaching import live_context, speech_coach, debate_simulator


def test_delivery_validation_and_official_fallback():
    assert check_code("invalid")["ok"] is False
    result = check_code("AA123456789BR")
    assert result["ok"] is True
    assert result["official_url"].startswith("https://rastreamento.correios.com.br/")


def test_delivery_storage_requires_confirmation(tmp_path, monkeypatch):
    import actions.delivery_tracker as mod
    monkeypatch.setattr(mod, "_STATE", tmp_path / "delivery.json")
    assert delivery_tracker("add", "AA123456789BR", False)["requires_confirmation"] is True
    assert delivery_tracker("add", "AA123456789BR", True)["ok"] is True
    assert "AA123456789BR" in delivery_tracker("list")["items"]


def test_context_is_opt_in_and_stops(tmp_path, monkeypatch):
    import actions.context_and_coaching as mod
    monkeypatch.setattr(mod, "_CONTEXT", tmp_path / "context.json")
    monkeypatch.setattr(mod, "_CAPTURE", tmp_path / "screen.jpg")
    assert live_context("start", False)["requires_confirmation"] is True
    assert live_context("start", True)["active"] is True
    assert live_context("stop")["active"] is False


def test_speech_coach_counts_fillers_and_debate_has_framework():
    report = speech_coach("analyze", "Eu tipo acho, né, que isso é assim. Tipo funciona.")
    assert report["filler_total"] >= 3
    debate = debate_simulator("analyze", "Criar um aplicativo local para organizar estudos", "PC modesto")
    assert debate["ok"] is True
    assert "counterarguments" in debate["framework"]


def test_removed_network_monitoring_is_not_part_of_feature_contract():
    from actions.security_guardian import security_guardian
    assert security_guardian("status")["network_monitoring"] is False


def test_desktop_generated_code_is_restricted_and_confirmed():
    from actions.desktop import _validate_generated_code, desktop_control
    assert _validate_generated_code("import os\nos.system('whoami')")
    assert _validate_generated_code("eval('2+2')")
    assert desktop_control({"action": "task", "task": "listar a área de trabalho", "confirmed": False}).startswith("Confirmação explícita")


def test_desktop_sandbox_does_not_expose_native_ctypes():
    from actions.desktop import _build_sandbox
    sandbox = _build_sandbox()
    assert "ctypes" not in sandbox
