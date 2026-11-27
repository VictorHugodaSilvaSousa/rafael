from __future__ import annotations

import json


def _configure(monkeypatch, tmp_path):
    from actions import capability_evolution as evolution
    monkeypatch.setattr(evolution, "STATE_PATH", tmp_path / "capability_evolution.json")
    return evolution


def test_proposal_is_local_and_creates_no_plugin_code(monkeypatch, tmp_path):
    evolution = _configure(monkeypatch, tmp_path)

    result = evolution.capability_evolution("propose", {
        "title": "Organizador de estudos",
        "goal": "Planejar sessões de estudo locais com revisão supervisionada.",
    })

    assert result["ok"] is True
    assert result["proposal"]["status"] == "PROPOSTA"
    assert not list(tmp_path.glob("*.py"))
    stored = json.loads((tmp_path / "capability_evolution.json").read_text(encoding="utf-8"))
    assert stored["proposals"][0]["goal"].startswith("Planejar")


def test_draft_and_approval_require_confirmation_and_never_execute(monkeypatch, tmp_path):
    evolution = _configure(monkeypatch, tmp_path)
    proposal = evolution.propose("Ajuda de planilha", "Revisar uma planilha local com prévia antes de salvar.")["proposal"]

    denied = evolution.capability_evolution("draft", {"proposal_id": proposal["id"], "confirmed": False})
    assert denied["ok"] is False
    drafted = evolution.capability_evolution("draft", {"proposal_id": proposal["id"], "confirmed": True})
    assert drafted["proposal"]["status"] == "RASCUNHO"
    assert drafted["proposal"]["draft"]["executesCode"] is False

    denied_approval = evolution.capability_evolution("approve", {"proposal_id": proposal["id"], "confirmed": False})
    assert denied_approval["ok"] is False
    approved = evolution.capability_evolution("approve", {"proposal_id": proposal["id"], "confirmed": True})
    assert approved["proposal"]["status"] == "APROVADA"
    assert approved["proposal"]["execution"] == "BLOQUEADA_ATÉ_REVISÃO_HUMANA"
    assert not list(tmp_path.glob("*.py"))


def test_risk_notes_keep_sensitive_capabilities_under_confirmation(monkeypatch, tmp_path):
    evolution = _configure(monkeypatch, tmp_path)
    result = evolution.propose("Instalador de ferramentas", "Instalar dependências e usar a internet para baixar ferramentas.")

    assert result["ok"] is True
    notes = " ".join(result["proposal"]["riskNotes"])
    assert "Instalações" in notes
    assert "rede" in notes.lower()
