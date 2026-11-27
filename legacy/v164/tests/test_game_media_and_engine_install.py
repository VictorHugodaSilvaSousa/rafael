from config_helpers import runtime_source
from pathlib import Path


def test_engine_preview_is_allowlisted_and_install_requires_confirmation():
    from actions.game_workspace import install_tool, preview_install

    preview = preview_install("godot")
    assert preview["ok"] is True
    assert preview["preview_only"] is True
    assert preview["package"] == "GodotEngine.GodotEngine"
    assert preview["confirmed_required"] is True

    denied = install_tool("godot", confirmed=False)
    assert denied["ok"] is False
    assert denied["requires_confirmation"] is True

    unknown = preview_install("random-executable")
    assert unknown["ok"] is False


def test_game_media_preview_and_confirmation(tmp_path):
    from actions.game_media import game_media_pack

    args = {
        "action": "preview",
        "game_name": "Projeto Alice",
        "engine": "godot",
        "genre": "RPG de ação",
        "items": ["personagem principal", "arena final"],
        "project_path": str(tmp_path),
    }
    preview = game_media_pack(args)
    assert preview["ok"] is True
    assert preview["preview_only"] is True
    assert len(preview["manifest"]["items"]) == 2
    assert not list(tmp_path.rglob("*.png"))

    denied = game_media_pack({**args, "action": "generate"})
    assert denied["ok"] is False
    assert denied["requires_confirmation"] is True


def test_game_media_generates_importable_assets_without_network(tmp_path, monkeypatch):
    import actions.game_media as module

    created_images = []

    def fake_create_game_asset(**kwargs):
        path = Path(kwargs["output_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"PNG-PLACEHOLDER")
        created_images.append(path)
        return {"ok": True, "output": str(path), "asset_kind": kwargs["kind"], "transparent": kwargs["kind"] in {"character", "particle"}}

    def fake_create_video(**kwargs):
        path = Path(kwargs["output_path"])
        path.write_bytes(b"MP4-PLACEHOLDER")
        return {"ok": True, "path": str(path)}

    monkeypatch.setattr(module, "create_game_asset", fake_create_game_asset)
    monkeypatch.setattr(module, "create_video", fake_create_video)

    result = module.game_media_pack({
        "action": "generate",
        "game_name": "Jogo Teste",
        "project_path": str(tmp_path),
        "items": ["capa"],
        "video": True,
        "confirmed": True,
    })

    assert result["ok"] is True
    assert result["mode"] == "local"
    assert len(created_images) == 1
    assert (tmp_path / "assets" / "generated" / "music_brief.md").exists()
    assert (tmp_path / "assets" / "generated" / "media_manifest.json").exists()
    assert (tmp_path / "assets" / "generated" / "game_assets.json").exists()
    assert (tmp_path / "assets" / "generated" / "storyboard.mp4").exists()


def test_game_media_assigns_real_asset_kinds(tmp_path, monkeypatch):
    import actions.game_media as module

    calls = []

    def fake_create_game_asset(**kwargs):
        path = Path(kwargs["output_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"PNG")
        calls.append(kwargs["kind"])
        return {"ok": True, "output": str(path), "asset_kind": kwargs["kind"]}

    monkeypatch.setattr(module, "create_game_asset", fake_create_game_asset)
    result = module.game_media_pack({
        "action": "generate", "project_path": str(tmp_path), "confirmed": True,
        "items": ["personagem principal", "floresta da fase", "partículas mágicas"],
    })

    assert result["ok"] is True
    assert calls == ["character", "environment", "particle"]


def test_game_media_creates_actual_local_assets(tmp_path):
    from PIL import Image
    from actions.game_media import game_media_pack

    result = game_media_pack({
        "action": "generate", "project_path": str(tmp_path), "confirmed": True,
        "items": ["personagem principal", "arena de batalha", "partículas mágicas"],
    })

    assert result["ok"] is True
    assert [asset["asset_kind"] for asset in result["assets"]] == ["character", "environment", "particle"]
    for asset in result["assets"]:
        with Image.open(asset["output"]) as image:
            assert image.getbbox() is not None
    assert (tmp_path / "assets" / "generated" / "game_assets.json").exists()


def test_configured_media_provider_never_falls_back_silently(tmp_path):
    from actions.game_media import game_media_pack

    result = game_media_pack({
        "action": "generate",
        "provider": "configured",
        "project_path": str(tmp_path),
        "confirmed": True,
    })
    assert result["ok"] is False
    assert result["provider_required"] is True
    assert not list(tmp_path.rglob("*"))


def test_game_media_import_is_not_required_by_startup():
    main_path = Path(__file__).resolve().parents[1] / "main.py"
    text = runtime_source(main_path.parent)
    assert 'game_media_pack = _lazy_action("actions.game_media", "game_media_pack")' in text
    assert 'elif name == "game_media"' in text
    assert "game_media_pack(parameters=args" in text
    assert 'from actions.game_media import' not in text
