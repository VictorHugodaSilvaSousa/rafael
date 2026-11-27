from __future__ import annotations


def test_command_center_overview_is_on_demand_and_preserves_audio():
    from actions.rafael_command_center import command_center

    result = command_center("overview")

    assert result["ok"] is True
    assert result["mode"] == "local_read_only"
    assert result["continuous_workers_started"] is False
    assert result["audio_changed"] is False
    assert result["microphone_changed"] is False
    assert {item["id"] for item in result["packs"]} == {
        "central_pc", "protecao", "produtividade", "estudo_criacao", "celular_casa", "evolucao",
    }


def test_command_center_recommends_existing_packs_without_execution():
    from actions.rafael_command_center import command_center

    result = command_center("recommend", {"goal": "quero estudar programação e criar jogos"})

    assert result["ok"] is True
    assert result["mode"] == "plan_only"
    assert result["audio_changed"] is False
    assert result["microphone_changed"] is False
    assert any(item["id"] == "estudo_criacao" for item in result["recommended_packs"])


def test_command_center_diagnostic_is_a_single_read_only_snapshot():
    from actions.rafael_command_center import command_center

    result = command_center("diagnostic")

    assert result["ok"] is True
    assert result["mode"] == "local_read_only"
    assert result["continuous_workers_started"] is False
    assert result["audio_changed"] is False
    assert result["microphone_changed"] is False
    assert "selected_profile" in result["profile"]


def test_command_center_brief_does_not_create_or_modify_productivity_data(monkeypatch, tmp_path):
    from actions import daily_planner
    from actions.rafael_command_center import command_center

    monkeypatch.setattr(daily_planner, "_STATE", tmp_path / "daily_planner.json")
    result = command_center("brief")

    assert result["ok"] is True
    assert result["mode"] == "local_read_only"
    assert result["productivity"]["tasks"]["total"] == 0
    assert result["continuous_workers_started"] is False
    assert not (tmp_path / "daily_planner.json").exists()


def test_command_center_creation_path_is_preview_only_for_low_end_game_plan():
    from actions.rafael_command_center import command_center

    result = command_center("creation_path", {"route": "jogos"})

    assert result["ok"] is True
    assert result["mode"] == "plan_only"
    assert result["route"] == "jogo"
    assert "game_environment" in result["tools"]
    assert result["continuous_workers_started"] is False
    assert result["audio_changed"] is False
    assert result["microphone_changed"] is False


def test_command_center_preflight_requires_confirmation_for_installation():
    from actions.rafael_command_center import command_center

    result = command_center("preflight", {"goal": "instalar uma engine para criar um jogo"})

    assert result["ok"] is True
    assert result["mode"] == "safety_check_only"
    assert result["risk"] == "alto"
    assert result["requires_confirmation"] is True
    assert result["executed"] is False
    assert result["continuous_workers_started"] is False
    assert result["audio_changed"] is False
    assert result["microphone_changed"] is False


def test_command_center_preflight_allows_read_only_diagnostic():
    from actions.rafael_command_center import command_center

    result = command_center("preflight", {"goal": "verificar o status do meu computador"})

    assert result["ok"] is True
    assert result["risk"] == "baixo"
    assert result["requires_confirmation"] is False
    assert result["executed"] is False


def test_command_center_connection_plan_keeps_wake_on_lan_local_and_disconnected():
    from actions.rafael_command_center import command_center

    result = command_center("connection_plan", {"target": "wake"})

    assert result["ok"] is True
    assert result["mode"] == "connection_plan_only"
    assert result["target"] == "rafael_wake"
    assert result["network_started"] is False
    assert result["continuous_workers_started"] is False
    assert result["requires_confirmation_before_connection"] is True
    assert result["audio_changed"] is False
    assert result["microphone_changed"] is False


def test_command_center_connection_plan_accepts_natural_wake_target():
    from actions.rafael_command_center import command_center

    result = command_center("connection_plan", {"target": "acordar o PC"})

    assert result["ok"] is True
    assert result["target"] == "rafael_wake"
    assert result["network_started"] is False


def test_command_center_recommendation_avoids_aliases_inside_unrelated_words():
    from actions.rafael_command_center import command_center

    result = command_center("recommend", {"goal": "quero estudar os costumes de um casamento"})

    assert result["ok"] is True
    recommended_ids = {pack["id"] for pack in result["recommended_packs"]}
    assert "celular_casa" not in recommended_ids


def test_command_center_rejects_unknown_pack_and_empty_goal():
    from actions.rafael_command_center import command_center

    assert command_center("pack", {"pack": "inexistente"})["ok"] is False
    assert command_center("recommend", {})["ok"] is False
