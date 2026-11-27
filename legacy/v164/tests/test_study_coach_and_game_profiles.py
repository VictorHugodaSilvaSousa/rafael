from __future__ import annotations


def test_study_coach_plan_cards_quiz_and_review(tmp_path, monkeypatch):
    from actions import study_coach as module
    monkeypatch.setattr(module, "_STATE", tmp_path / "study.json")
    plan = module.study_coach({"action": "create_plan", "topic": "Python", "level": "iniciante", "days": 5})
    assert plan["ok"] is True
    card = module.study_coach({"action": "add_card", "topic": "Python", "front": "O que é uma lista?", "back": "Uma coleção ordenada e mutável."})
    assert card["ok"] is True
    quiz = module.study_coach({"action": "quiz", "topic": "Python", "count": 2})
    assert quiz["ok"] is True
    assert len(quiz["quiz"]["questions"]) == 2
    card_id = card["card"]["id"]
    rated = module.study_coach({"action": "rate_card", "card_id": card_id, "rating": 5})
    assert rated["ok"] is True
    assert rated["card"]["interval_days"] >= 5


def test_study_coach_material_catalog_does_not_read_content(tmp_path, monkeypatch):
    from actions import study_coach as module
    monkeypatch.setattr(module, "_STATE", tmp_path / "study.json")
    material = tmp_path / "aula.txt"
    material.write_text("conteúdo local", encoding="utf-8")
    result = module.study_coach({"action": "add_material", "path": str(material)})
    assert result["ok"] is True
    assert result["material"]["name"] == "aula.txt"


def test_game_profiles_activation_needs_confirmation(tmp_path, monkeypatch):
    from actions import game_profiles as module
    monkeypatch.setattr(module, "_STATE", tmp_path / "games.json")
    created = module.game_profiles({"action": "create", "game_name": "Meu Jogo", "preset": "low"})
    assert created["ok"] is True
    assert module.game_profiles({"action": "activate", "game_name": "Meu Jogo"})["requires_confirmation"] is True
    activated = module.game_profiles({"action": "activate", "game_name": "Meu Jogo", "confirmed": True})
    assert activated["ok"] is True
    assert activated["active_profile"]["game_name"] == "Meu Jogo"


def test_game_profiles_backup_preview_and_confirm(tmp_path, monkeypatch):
    from actions import game_profiles as module
    monkeypatch.setattr(module, "_STATE", tmp_path / "games.json")
    save = tmp_path / "save.dat"
    save.write_bytes(b"save")
    output = tmp_path / "save.zip"
    preview = module.game_profiles({"action": "backup_preview", "save_paths": [str(save)], "output_path": str(output)})
    assert preview["ok"] is True and preview["preview_only"] is True
    result = module.game_profiles({"action": "backup_saves", "save_paths": [str(save)], "output_path": str(output), "confirmed": True})
    assert result["ok"] is True
    assert output.exists()
