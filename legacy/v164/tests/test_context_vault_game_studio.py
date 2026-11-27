from pathlib import Path


def test_context_capsule_masks_secrets_and_requires_confirmation(tmp_path, monkeypatch):
    import actions.context_capsule as module

    monkeypatch.setattr(module, "_CAPSULE_DIR", tmp_path / "capsules")
    preview = module.context_capsule({
        "action": "preview",
        "capsule_id": "sessao-demo",
        "objective": "Organizar projeto",
        "notes": "api_key=SENHA123 e contato alice@example.com",
    })
    assert preview["ok"] is True
    assert preview["preview_only"] is True
    assert "SENHA123" not in preview["capsule"]["notes"]
    assert "[REDACTED]" in preview["capsule"]["notes"]
    assert "alice@example.com" not in preview["capsule"]["notes"]

    saved = module.context_capsule({
        "action": "save",
        "capsule_id": "sessao-demo",
        "objective": "Organizar projeto",
        "pending": ["revisar arquivos"],
    })
    assert saved["ok"] is True
    denied = module.context_capsule({"action": "delete", "capsule_id": "sessao-demo"})
    assert denied["requires_confirmation"] is True
    deleted = module.context_capsule({"action": "delete", "capsule_id": "sessao-demo", "confirmed": True})
    assert deleted["deleted"] == "sessao-demo"


def test_knowledge_vault_is_explicit_and_searches_locally(tmp_path, monkeypatch):
    import actions.knowledge_vault as module

    state = tmp_path / "vault.json"
    root = tmp_path / "knowledge"
    root.mkdir()
    (root / "aula.md").write_text("Fotossíntese transforma luz em energia química.", encoding="utf-8")
    monkeypatch.setattr(module, "_STATE", state)
    monkeypatch.setattr(module, "_DEFAULT_ROOT", root)

    added = module.knowledge_vault({"action": "add_root", "path": str(root)})
    assert added["ok"] is True
    indexed = module.knowledge_vault({"action": "index"})
    assert indexed["indexed"] == 1
    found = module.knowledge_vault({"action": "search", "query": "energia química"})
    assert found["ok"] is True
    assert found["results"]
    assert found["results"][0]["name"] == "aula.md"
    denied = module.knowledge_vault({"action": "clear"})
    assert denied["requires_confirmation"] is True


def test_game_studio_generates_blueprint_without_execution(tmp_path):
    from actions.game_studio import game_studio

    args = {
        "action": "preview",
        "game_name": "As Crônicas de Alice",
        "engine": "godot",
        "genre": "RPG de ação",
        "premise": "Um herói precisa unir três reinos antes de uma guerra dimensional.",
        "titles": ["O Chamado", "A Ruptura", "O Pacto"],
        "characters": ["Alice", "Ayla", "Varek"],
    }
    preview = game_studio(args)
    assert preview["ok"] is True
    assert preview["preview_only"] is True
    assert "trilogy.md" in preview["artifacts"]
    assert "RPG de ação" in preview["artifacts"]["narrative.md"]

    denied = game_studio({**args, "action": "save", "project_path": str(tmp_path)})
    assert denied["requires_confirmation"] is True
    saved = game_studio({**args, "action": "save", "project_path": str(tmp_path), "confirmed": True})
    assert saved["ok"] is True
    assert (tmp_path / "design" / "music.md").exists()
    assert (tmp_path / "design" / "programming.md").exists()
