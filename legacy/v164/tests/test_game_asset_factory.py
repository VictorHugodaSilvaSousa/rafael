from pathlib import Path


def test_character_sheet_is_transparent_and_has_animation_metadata(tmp_path):
    from PIL import Image
    from actions.game_asset_factory import create_game_asset

    target = tmp_path / "hero.png"
    result = create_game_asset("herói de fantasia original", str(target), kind="character", confirmed=True)

    assert result["ok"] is True
    assert result["transparent"] is True
    assert result["sprite_sheet"]["columns"] == 4
    assert set(result["animations"]) == {"idle", "walk", "action", "recover"}
    with Image.open(target) as image:
        assert image.mode == "RGBA"
        assert image.getbbox() is not None


def test_particle_atlas_is_transparent_and_lite_capped(tmp_path):
    from PIL import Image
    from actions.game_asset_factory import create_game_asset

    target = tmp_path / "magic.png"
    result = create_game_asset("magia azul original", str(target), kind="particle", confirmed=True)

    assert result["ok"] is True
    assert result["transparent"] is True
    assert result["recommended"]["max_instances_lite"] == 48
    with Image.open(target) as image:
        assert image.mode == "RGBA"
        assert image.getbbox() is not None


def test_game_asset_factory_requires_confirmation_and_never_uses_shell(tmp_path):
    from actions import game_asset_factory

    blocked = game_asset_factory.create_game_asset("teste", str(tmp_path / "x.png"), kind="environment")
    assert blocked["ok"] is False
    assert blocked["requires_confirmation"] is True
    text = Path(game_asset_factory.__file__).read_text(encoding="utf-8")
    assert "subprocess" not in text
    assert "os.system" not in text
