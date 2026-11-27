from __future__ import annotations

import pytest


def _isolated(monkeypatch, tmp_path):
    from actions import skill_registry
    from core import evolution_manager as evo

    evolution_dir = tmp_path / "evolution"
    monkeypatch.setattr(evo, "EVOLUTION_DIR", evolution_dir)
    monkeypatch.setattr(evo, "STATE_FILE", evolution_dir / "state.json")
    monkeypatch.setattr(skill_registry, "SKILLS_DIR", tmp_path / "skills")
    return evo


def test_evolution_status_protects_audio_and_forbids_dynamic_code():
    from core import evolution_manager as evo

    state = evo.status()
    assert state["mode"] == "supervised_local"
    assert state["dynamic_code_execution"] is False
    assert state["audio_changed"] is False
    assert "audio_pcm_callback" in state["protected_contracts"]
    with pytest.raises(RuntimeError):
        evo._execute_generated_code("print('blocked')")


def test_evolution_observations_are_limited_and_secrets_are_rejected(monkeypatch, tmp_path):
    evo = _isolated(monkeypatch, tmp_path)
    assert evo.observe({"category": "preference", "key": "speech_pace", "value": "slow"})["ok"] is True
    denied = evo.observe({"category": "general", "key": "api_token", "value": "secret"})
    assert denied["ok"] is False
    assert evo.observations()["preferences"]["speech_pace"]["value"] == "slow"


def test_evolution_proposal_requires_test_approval_and_supports_revert(monkeypatch, tmp_path):
    evo = _isolated(monkeypatch, tmp_path)
    proposal = evo.propose({
        "name": "abrir-google",
        "description": "Abrir o Google quando eu pedir",
        "triggers": ["entre no Google"],
        "steps": [{"action": "open_url", "url": "google"}],
    })
    assert proposal["ok"] is True
    proposal_id = proposal["proposal"]["id"]

    not_tested = evo.approve({"proposal_id": proposal_id, "confirmed": True})
    assert not_tested["ok"] is False
    tested = evo.test_proposal({"proposal_id": proposal_id})
    assert tested["ok"] is True
    assert tested["sandbox"] == "simulation_only"

    denied = evo.approve({"proposal_id": proposal_id, "confirmed": False})
    assert denied["ok"] is False
    activated = evo.approve({"proposal_id": proposal_id, "confirmed": True})
    assert activated["ok"] is True
    assert activated["audio_changed"] is False

    reverted = evo.revert({"proposal_id": proposal_id, "confirmed": True})
    assert reverted["ok"] is True
    assert reverted["audio_changed"] is False


def test_evolution_rejects_invalid_or_unbounded_proposals(monkeypatch, tmp_path):
    evo = _isolated(monkeypatch, tmp_path)
    invalid = evo.propose({
        "name": "execucao",
        "description": "Não deve executar código",
        "steps": [{"action": "exec", "code": "os.system('whoami')"}],
    })
    assert invalid["ok"] is False
    too_long = evo.observe({"category": "general", "key": "x", "value": "a" * 1000})
    assert too_long["ok"] is True
    assert len(evo.observations()["events"][0]["value"]) <= 240
