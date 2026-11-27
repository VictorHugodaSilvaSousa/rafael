from __future__ import annotations

import json

from actions.game_production import game_production


def test_preview_is_local_and_does_not_create_project(tmp_path):
    root = tmp_path / "jogo"
    result = game_production({"action": "preview", "project_path": str(root), "game_name": "Luz", "engine": "godot", "assets": ["personagem", "arma", "partículas"]})
    assert result["ok"] is True
    assert result["preview_only"] is True
    assert [asset["kind"] for asset in result["assets"]] == ["character", "weapon", "particle"]
    assert not root.exists()


def test_create_requires_confirmation(tmp_path):
    result = game_production({"action": "create", "project_path": str(tmp_path / "jogo"), "assets": ["character"]})
    assert result["ok"] is False
    assert result["requires_confirmation"] is True


def test_create_generates_real_assets_manifest_and_registry(tmp_path):
    root = tmp_path / "jogo"
    result = game_production({"action": "create", "project_path": str(root), "game_name": "Kael", "engine": "godot", "environment": "floresta", "assets": ["character", "npc", "weapon", "item", "environment", "particle"], "confirmed": True})
    assert result["ok"] is True
    assert result["generated_count"] == 6
    manifest_path = root / "assets" / "generated" / "game_production_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert {asset["kind"] for asset in manifest["assets"]} == {"character", "npc", "weapon", "item", "environment", "particle"}
    assert all((root / asset["path"]).is_file() for asset in manifest["assets"])
    assert (root / "scripts" / "generated_content_registry.gd").is_file()
    assert (root / "assets" / "environment" / "particle_presets.json").is_file()


def test_validate_reports_missing_asset(tmp_path):
    root = tmp_path / "jogo"
    created = game_production({"action": "create", "project_path": str(root), "assets": ["item"], "confirmed": True})
    assert created["ok"] is True
    manifest = json.loads((root / "assets" / "generated" / "game_production_manifest.json").read_text(encoding="utf-8"))
    (root / manifest["assets"][0]["path"]).unlink()
    result = game_production({"action": "validate", "project_path": str(root)})
    assert result["ok"] is False
    assert result["missing"]
