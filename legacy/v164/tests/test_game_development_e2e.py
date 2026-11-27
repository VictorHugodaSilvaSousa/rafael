from pathlib import Path

import pytest

from actions.game_development import game_development


ENGINES = ("godot", "unity", "unreal", "blender", "phaser", "babylon")
ACTIONS = (
    "scaffold",
    "design",
    "character",
    "map",
    "assets",
    "performance",
    "animation",
    "mod_template",
    "quality",
    "prototype",
)


@pytest.mark.parametrize("engine", ENGINES)
def test_all_game_actions_create_nonempty_files(tmp_path: Path, engine: str):
    for action in ACTIONS:
        root = tmp_path / engine / action
        result = game_development(
            {
                "action": action,
                "engine": engine,
                "project_path": str(root),
                "project_name": "RafaelTestGame",
                "description": "Teste automatizado de jogo 2D e 3D",
                "genre": "aventura",
                "platform": "PC fraco",
                "art_style": "low poly",
            }
        )
        assert result["ok"] is True, (engine, action, result)
        generated = []
        for item in result["files"]:
            status, relative = item.split(": ", 1)
            assert status in {"criado", "preservado"}
            generated.append(relative)
        assert generated, (engine, action, result)
        assert all((root / relative).exists() for relative in generated)
        assert all((root / relative).stat().st_size > 0 for relative in generated)


@pytest.mark.parametrize(
    ("alias", "normalized"),
    [
        ("Godot 4", "godot"),
        ("godot engine", "godot"),
        ("Unity", "unity"),
        ("Unreal 5", "unreal"),
        ("Blender 4", "blender"),
        ("Phaser.js", "phaser"),
        ("Babylon.js", "babylon"),
        ("babylon js", "babylon"),
    ],
)
def test_engine_aliases_work_in_prototype(tmp_path: Path, alias: str, normalized: str):
    result = game_development(
        {
            "action": "prototype",
            "engine": alias,
            "project_path": str(tmp_path / normalized),
        }
    )
    assert result["ok"] is True
    assert result["engine"] == normalized
    assert (tmp_path / normalized / "PROTOTYPE_SCOPE.md").exists()


def test_review_and_check_are_read_only_and_report_errors(tmp_path: Path):
    root = tmp_path / "review"
    root.mkdir()
    original = root / "safe.py"
    original.write_text("print('safe')\n", encoding="utf-8")
    syntax = root / "broken.py"
    syntax.write_text("def broken(:\n", encoding="utf-8")

    review = game_development({"action": "review", "project_path": str(root)})
    check = game_development({"action": "check", "project_path": str(root)})

    assert review["ok"] is True
    assert check["ok"] is False
    assert check["python_files_checked"] == 2
    assert original.read_text(encoding="utf-8") == "print('safe')\n"
    assert syntax.read_text(encoding="utf-8") == "def broken(:\n"


def test_invalid_action_is_rejected_without_creating_project(tmp_path: Path):
    root = tmp_path / "invalid"
    result = game_development(
        {"action": "run_generated_code", "engine": "godot", "project_path": str(root)}
    )
    assert result["ok"] is False
    assert not root.exists()


@pytest.mark.parametrize("engine", ENGINES)
def test_full_scaffold_has_qa_manifest_slice_and_mod_contract(tmp_path: Path, engine: str):
    import json

    root = tmp_path / engine
    result = game_development(
        {
            "action": "full_scaffold",
            "engine": engine,
            "project_path": str(root),
            "project_name": "RafaelFullTest",
            "description": "Jogo de teste completo",
            "genre": "aventura",
            "platform": "PC fraco",
            "art_style": "low poly",
        }
    )
    assert result["ok"] is True
    manifest = json.loads((root / "design" / "ASSET_MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["engine"] == engine
    assert (root / "tests" / "SMOKE_TESTS.md").stat().st_size > 0
    assert (root / "PROTOTYPE_SCOPE.md").stat().st_size > 0
    assert (root / "TECHNICAL_DESIGN.md").stat().st_size > 0
    assert (root / "mods" / "manifest.json").stat().st_size > 0


def test_overwrite_is_required_to_change_existing_generated_document(tmp_path: Path):
    root = tmp_path / "overwrite"
    first = game_development(
        {"action": "prototype", "engine": "godot", "project_path": str(root), "description": "primeiro"}
    )
    assert first["ok"] is True
    target = root / "PROTOTYPE_SCOPE.md"
    target.write_text("alteração manual", encoding="utf-8")

    preserved = game_development(
        {"action": "prototype", "engine": "godot", "project_path": str(root), "description": "segundo"}
    )
    assert preserved["ok"] is True
    assert target.read_text(encoding="utf-8") == "alteração manual"

    overwritten = game_development(
        {
            "action": "prototype",
            "engine": "godot",
            "project_path": str(root),
            "description": "terceiro",
            "overwrite": True,
        }
    )
    assert overwritten["ok"] is True
    assert "terceiro" in target.read_text(encoding="utf-8")
