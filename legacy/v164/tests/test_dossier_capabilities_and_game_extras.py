from __future__ import annotations


def test_research_dossier_is_on_demand_and_can_save(tmp_path, monkeypatch):
    import actions.web_search as search
    from actions import research_dossier as module
    monkeypatch.setattr(search, "web_search", lambda parameters, player=None: "Síntese com fonte https://example.org/fonte.")
    monkeypatch.setattr(module, "_DOSSIER_DIR", tmp_path / "dossiers")
    result = module.research_dossier({"action": "create", "query": "tema de teste"})
    assert result["ok"] is True
    assert result["saved"] is True
    assert result["source_count"] == 1
    assert list((tmp_path / "dossiers").glob("*.md"))


def test_capability_status_is_read_only(tmp_path, monkeypatch):
    from actions import capability_status as module
    config = tmp_path / "api_keys.json"
    config.write_text('{"performance":{"profile":"lite","ultra_lite":true,"essential_mode":true,"background_workers":{"dashboard":false}}}', encoding="utf-8")
    monkeypatch.setattr(module, "_CONFIG", config)
    result = module.capability_status()
    assert result["ok"] is True
    assert result["performance"]["essential_mode"] is True
    assert result["camera"]["active"] is False
    assert result["continuous_workers"]["active"] is False


def test_game_library_mod_compare_and_stream_profile(tmp_path, monkeypatch):
    from actions import game_profiles as module
    monkeypatch.setattr(module, "_STATE", tmp_path / "games.json")
    library = tmp_path / "library"
    game = library / "Meu Jogo"
    game.mkdir(parents=True)
    (game / "game.exe").write_bytes(b"exe")
    inventory = module.game_profiles({"action": "library_inventory", "path": str(library)})
    assert inventory["ok"] is True
    assert inventory["games"][0]["name"] == "Meu Jogo"
    first, second = tmp_path / "mods1", tmp_path / "mods2"
    first.mkdir(); second.mkdir()
    (first / "a.pak").write_bytes(b"one")
    (second / "a.pak").write_bytes(b"two")
    compared = module.game_profiles({"action": "mod_compare", "path": str(first), "path_b": str(second)})
    assert compared["ok"] is True
    assert "a.pak" in compared["same_names_changed_size"]
    preview = module.game_profiles({"action": "stream_profile", "game_name": "Meu Jogo"})
    assert preview["preview_only"] is True
    saved = module.game_profiles({"action": "stream_profile", "game_name": "Meu Jogo", "confirmed": True})
    assert saved["ok"] is True
