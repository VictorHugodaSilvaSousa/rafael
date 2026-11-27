from pathlib import Path

import pytest

from actions.game_development import game_development


def test_plan_creates_project_docs(tmp_path: Path):
    result = game_development({
        "action": "plan",
        "engine": "godot4",
        "project_path": str(tmp_path / "game"),
        "description": "Jogo de plataforma leve",
        "genre": "plataforma",
    })
    assert result["ok"] is True
    assert (tmp_path / "game" / "PLAN.md").exists()
    assert (tmp_path / "game" / "STRUCTURE.md").exists()


def test_scaffold_does_not_overwrite_existing_file(tmp_path: Path):
    root = tmp_path / "game"
    root.mkdir()
    (root / "PLAN.md").write_text("manual", encoding="utf-8")
    result = game_development({
        "action": "scaffold",
        "engine": "godot",
        "project_path": str(root),
        "description": "Jogo 2D",
    })
    assert result["ok"] is True
    assert (root / "PLAN.md").read_text(encoding="utf-8") == "manual"
    assert (root / "project.godot").exists()


def test_animation_templates_are_engine_specific(tmp_path: Path):
    result = game_development({
        "action": "animation",
        "engine": "blender",
        "project_path": str(tmp_path / "game"),
    })
    assert result["ok"] is True
    assert (tmp_path / "game" / "scripts" / "create_animation.py").exists()


def test_mod_template_has_no_bypass_instructions(tmp_path: Path):
    result = game_development({
        "action": "mod_template",
        "engine": "unity",
        "project_path": str(tmp_path / "game"),
        "project_name": "Meu Jogo",
    })
    assert result["ok"] is True
    text = (tmp_path / "game" / "mods" / "README.md").read_text(encoding="utf-8")
    assert "anti-cheat" in text
    assert (tmp_path / "game" / "mods" / "manifest.json").exists()


def test_review_detects_unsafe_shell_pattern(tmp_path: Path):
    root = tmp_path / "game"
    root.mkdir()
    (root / "bad.py").write_text("import os\nos.system('echo x')\n", encoding="utf-8")
    result = game_development({"action": "review", "project_path": str(root)})
    assert result["ok"] is True
    assert any(item["severity"] == "critical" for item in result["findings"])


def test_check_reports_python_syntax(tmp_path: Path):
    root = tmp_path / "game"
    root.mkdir()
    (root / "good.py").write_text("print('ok')\n", encoding="utf-8")
    (root / "bad.py").write_text("def broken(:\n", encoding="utf-8")
    result = game_development({"action": "check", "project_path": str(root)})
    assert result["ok"] is False
    assert result["python_files_checked"] == 2


@pytest.mark.parametrize("engine", ["godot", "unity", "unreal", "blender", "phaser", "babylon"])
def test_full_scaffold_covers_all_supported_engines(tmp_path: Path, engine: str):
    root = tmp_path / engine
    result = game_development({
        "action": "full_scaffold",
        "engine": engine,
        "project_path": str(root),
        "description": "Jogo de aventura com exploração",
        "genre": "aventura",
    })
    assert result["ok"] is True
    assert (root / "PLAN.md").exists()
    assert (root / "design" / "GAME_DESIGN.md").exists()
    assert (root / "design" / "CHARACTERS.md").exists()
    assert (root / "design" / "LEVELS.md").exists()
    assert (root / "design" / "ASSET_BRIEF.md").exists()
    assert (root / "design" / "PERFORMANCE.md").exists()


def test_unreal_scaffold_contains_module_and_character_files(tmp_path: Path):
    root = tmp_path / "unreal"
    result = game_development({
        "action": "full_scaffold",
        "engine": "unreal engine",
        "project_path": str(root),
    })
    assert result["ok"] is True
    assert (root / "Source" / "RafaelGame" / "RafaelGame.Build.cs").exists()
    assert (root / "Source" / "RafaelGame" / "RafaelCharacter.h").exists()
    assert (root / "Config" / "DefaultEngine.ini").exists()


def test_quality_pipeline_creates_production_documents(tmp_path: Path):
    result = game_development({
        "action": "quality",
        "engine": "godot 4",
        "project_path": str(tmp_path / "quality"),
        "description": "Jogo 2D de aventura",
        "genre": "aventura",
        "platform": "PC fraco",
        "art_style": "pixel art",
    })
    assert result["ok"] is True
    root = tmp_path / "quality"
    assert (root / "design" / "PRODUCTION_PIPELINE.md").exists()
    assert (root / "design" / "ANIMATION_PLAN.md").exists()
    assert (root / "design" / "BUG_TRIAGE.md").exists()
    assert (root / "design" / "ASSET_MANIFEST.json").exists()
    assert "PC fraco" in (root / "design" / "PRODUCTION_PIPELINE.md").read_text(encoding="utf-8")


def test_full_scaffold_includes_quality_and_mod_files(tmp_path: Path):
    result = game_development({
        "action": "full_scaffold",
        "engine": "unreal 5",
        "project_path": str(tmp_path / "unreal_quality"),
        "project_name": "Aventura Alice",
        "description": "Vertical slice de exploração",
    })
    assert result["ok"] is True
    root = tmp_path / "unreal_quality"
    assert (root / "design" / "PRODUCTION_PIPELINE.md").exists()
    assert (root / "tests" / "SMOKE_TESTS.md").exists()
    assert (root / "mods" / "manifest.json").exists()


def test_debug_alias_uses_static_review(tmp_path: Path):
    root = tmp_path / "debug"
    root.mkdir()
    (root / "example.py").write_text("print('safe')\n", encoding="utf-8")
    result = game_development({"action": "debug", "project_path": str(root)})
    assert result["ok"] is True
    assert result["findings"] == []


def test_new_engine_aliases_are_normalized(tmp_path: Path):
    result = game_development({
        "action": "plan",
        "engine": "Babylon.js",
        "project_path": str(tmp_path / "babylon"),
    })
    assert result["ok"] is True
    assert result["engine"] == "babylon"
    text = (tmp_path / "babylon" / "PLAN.md").read_text(encoding="utf-8")
    assert "**Engine:** babylon" in text


def test_full_scaffold_preserves_existing_files_without_overwrite(tmp_path: Path):
    root = tmp_path / "preserve"
    root.mkdir()
    design = root / "design"
    design.mkdir()
    target = design / "PRODUCTION_PIPELINE.md"
    target.write_text("manual review", encoding="utf-8")
    result = game_development({
        "action": "full_scaffold",
        "engine": "phaser",
        "project_path": str(root),
    })
    assert result["ok"] is True
    assert target.read_text(encoding="utf-8") == "manual review"


def test_web_scaffold_package_contains_only_selected_engine_dependency(tmp_path: Path):
    import json

    for engine, dependency in (("babylon", "@babylonjs/core"), ("phaser", "phaser")):
        root = tmp_path / engine
        result = game_development({"action": "scaffold", "engine": engine, "project_path": str(root)})
        assert result["ok"] is True
        package = json.loads((root / "package.json").read_text(encoding="utf-8"))
        assert set(package["dependencies"]) == {dependency}
        assert all(value is not None for value in package["dependencies"].values())
        assert (root / "src" / "main.ts").exists()


def test_vertical_slice_creates_scope_and_runtime_contract(tmp_path: Path):
    result = game_development({
        "action": "vertical_slice",
        "engine": "Unity",
        "project_path": str(tmp_path / "slice"),
        "description": "Arena 3D curta",
        "genre": "ação",
        "platform": "PC fraco",
        "art_style": "low poly",
    })
    assert result["ok"] is True
    root = tmp_path / "slice"
    assert (root / "PROTOTYPE_SCOPE.md").exists()
    assert (root / "TECHNICAL_DESIGN.md").exists()
    checklist = (root / "tests" / "VERTICAL_SLICE_CHECKLIST.md").read_text(encoding="utf-8")
    assert "PC fraco" in (root / "PROTOTYPE_SCOPE.md").read_text(encoding="utf-8")
    assert "salvamento" in (root / "TECHNICAL_DESIGN.md").read_text(encoding="utf-8")
    assert "Nenhum asset" in checklist
