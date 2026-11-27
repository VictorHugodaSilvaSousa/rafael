import json

from actions.game_environment import game_environment_pack


def test_environment_preview_is_read_only(tmp_path):
    destination = tmp_path / "adventure"
    result = game_environment_pack({
        "action": "preview",
        "game_name": "Vale Luminar",
        "engine": "godot",
        "environment_type": "labirinto",
        "project_path": str(destination),
        "performance_profile": "lite",
    })

    assert result["ok"] is True
    assert result["preview_only"] is True
    assert result["layout_summary"]["dimensions"]["tiles_x"] % 2 == 1
    assert result["particle_summary"]["global_particle_cap"] == 96
    assert not destination.exists()


def test_environment_create_requires_confirmation(tmp_path):
    destination = tmp_path / "adventure"
    result = game_environment_pack({
        "action": "create",
        "game_name": "Vale Luminar",
        "environment_type": "floresta",
        "project_path": str(destination),
    })

    assert result["ok"] is False
    assert result["requires_confirmation"] is True
    assert not destination.exists()


def test_environment_create_generates_portable_local_artifacts(tmp_path):
    destination = tmp_path / "adventure"
    result = game_environment_pack({
        "action": "create",
        "game_name": "Vale Luminar",
        "engine": "godot",
        "environment_type": "caverna",
        "particle_effects": ["gotas", "brilho de cristal"],
        "project_path": str(destination),
        "confirmed": True,
    })

    output = destination / "assets" / "environment"
    assert result["ok"] is True
    assert (output / "environment_plan.md").is_file()
    assert (output / "map_preview.svg").is_file()
    layout = json.loads((output / "level_layout.json").read_text(encoding="utf-8"))
    particles = json.loads((output / "particle_presets.json").read_text(encoding="utf-8"))
    assert layout["environment_type"] == "caverna"
    assert layout["grid"]
    assert particles["effects"][0]["pooling"] is True
    assert particles["global_particle_cap"] == 96
