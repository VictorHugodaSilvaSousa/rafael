def test_decision_matrix_ranks_local_options():
    from actions.context_and_coaching import decision_matrix

    result = decision_matrix(
        "analyze",
        ["Opção A", "Opção B"],
        [
            {"name": "Custo", "weight": 4, "scores": {"Opção A": 9, "Opção B": 6}},
            {"name": "Qualidade", "weight": 5, "scores": {"Opção A": 7, "Opção B": 9}},
        ],
    )
    assert result["ok"] is True
    assert result["local_only"] is True
    assert result["ranking"][0]["option"] == "Opção A"


def test_decision_matrix_rejects_missing_score():
    from actions.context_and_coaching import decision_matrix

    result = decision_matrix("analyze", ["A", "B"], [{"name": "Custo", "weight": 3, "scores": {"A": 8}}])
    assert result["ok"] is False
    assert "B" in result["message"]


def test_first_principles_is_preview_then_requires_confirmation_to_save(tmp_path, monkeypatch):
    import actions.context_and_coaching as module

    monkeypatch.setattr(module, "_PRINCIPLES", tmp_path / "plans.json")
    preview = module.first_principles_decon("analyze", "Planejar um jogo leve para computadores fracos.", "Protótipo jogável")
    assert preview["ok"] is True
    assert preview["preview_only"] is True
    denied = module.first_principles_decon("save", "Planejar um jogo leve para computadores fracos.", confirmed=False)
    assert denied["requires_confirmation"] is True
    saved = module.first_principles_decon("save", "Planejar um jogo leve para computadores fracos.", plan_name="jogo-lite", confirmed=True)
    assert saved["ok"] is True
    assert (tmp_path / "plans.json").exists()
