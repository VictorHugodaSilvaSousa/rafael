"""Esquadrões (engenharia, operação do PC, estudos): papéis em fila com permissões limitadas. Sem rede e sem LLM."""
from core import squads


def think(agent, prompt):
    return "Errou: confundiu X com Y." if "PAPEL @corretor" in prompt else f"[{agent}] ok"


def test_squad_names_and_roles():
    assert squads.squad_key("Engenharia") == "eng" and squads.squad_key("banca") == "estudos" and squads.squad_key("x") == ""
    assert {r for roles in squads.SQUADS.values() for r in roles} == set(squads.ROLES)
    assert squads.ROLES["arquiteto"]["tools"].startswith("só leitura") and squads.ROLES["corretor"]["tools"] == "escrita só em revisao.md"


def test_triage_and_guard_are_local_rules():
    assert squads.triage("o que é um processo zumbi?") == "consulta" and squads.triage("organiza a pasta downloads") == "acao"
    assert not squads.guard("apaga a pasta temp")["allowed"] and squads.guard("abre o bloco de notas")["allowed"]


def test_eng_squad_plans_then_hands_to_dev_and_qa():
    calls = []
    out = squads.run_squad("eng", "criar função de login", think, lambda agent, task: calls.append((agent, task)) or {"ok": True})
    assert [s["role"] for s in out["steps"]] == ["arquiteto", "dev", "qa"] and calls[0][0] == "OFICINA"
    assert "PLANO" in calls[0][1] and "@qa" in calls[0][1] and out["ok"]


def test_pc_squad_blocks_destructive_until_confirmed():
    calls = []
    launch = lambda agent, task: calls.append(task) or {"ok": True}
    blocked = squads.run_squad("pc", "apaga a pasta downloads", think, launch)
    assert blocked["blocked"] and blocked["needs_confirmation"] and not calls
    allowed = squads.run_squad("pc", "apaga a pasta downloads", think, launch, confirm=True)
    assert allowed["ok"] and calls and [s["role"] for s in allowed["steps"]] == ["triagem", "guardiao", "operador"]
    assert squads.run_squad("pc", "abre o bloco de notas", think, launch)["ok"] and len(calls) == 2


def test_pc_squad_answers_simple_questions_without_executing():
    calls = []
    out = squads.run_squad("pc", "o que é um processo?", think, lambda *a: calls.append(a) or {"ok": True})
    assert out["ok"] and not calls and out["steps"][0]["text"] == "consulta"


def test_study_squad_challenges_then_corrects_and_saves_weak_points(tmp_path, monkeypatch):
    monkeypatch.setattr(squads, "STATE_PATH", tmp_path / "squads.json")
    review = tmp_path / "revisao.md"
    first = squads.run_squad("estudos", "ponteiros em C", think)
    assert "Desafio" in first["message"] and [s["role"] for s in first["steps"]] == ["tutor", "examinador"]
    second = squads.run_squad("estudos", "", think, answer="ponteiro é uma variável", review_path=review)
    assert second["steps"][0]["role"] == "corretor" and "revisao.md" in second["message"]
    assert "ponteiros em C" in review.read_text(encoding="utf-8")


def test_invalid_requests():
    assert not squads.run_squad("nada", "x", think)["ok"] and not squads.run_squad("eng", "", think)["ok"]


def test_action_is_wired_in_the_crew_tool():
    from actions import ias_stark as tool

    assert "esquadrao" in tool.DECLARATION["description"] and "squad" in tool.DECLARATION["parameters"]["properties"]
