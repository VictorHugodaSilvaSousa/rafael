"""Kanban e equipe em paralelo: planejamento, cartões e fechamento de lote (lançador de mentira)."""
import json

from actions import ias_stark as tool
from core import kanban as kb
from core.kanban import Kanban, plan_team
from core.stark_crew import AGENTS

ROUTE = lambda text: "FAXINA" if "limp" in text else "OFICINA" if "codigo" in text or "código" in text else "JARVIS"  # noqa: E731


def test_cards_lifecycle_and_cap(tmp_path):
    board = Kanban(tmp_path / "k.json")
    card = board.add("limpar downloads", "FAXINA", "b1")
    assert board.cards("todo")[0]["id"] == card["id"] and not board.batch_finished("b1")
    board.update(card["id"], "done", "movi 3 arquivos")
    assert board.batch_finished("b1") and board.summary()["done"] == ["FAXINA: limpar downloads"]
    assert board.update(card["id"], "inexistente") is None and board.update("nada", "done") is None
    for n in range(100):
        board.add(f"t{n}", "JARVIS")
    assert len(board.cards()) <= kb.MAX_CARDS


def test_corrupt_file_is_harmless(tmp_path):
    path = tmp_path / "k.json"
    path.write_text("{quebrado", encoding="utf-8")
    assert Kanban(path).cards() == [] and Kanban(path).add("x", "JARVIS")["status"] == "todo"


def test_plan_without_llm_splits_on_verbs_and_routes():
    tasks = plan_team("limpa meus downloads e pesquisa preço de notebook", AGENTS, None, ROUTE)
    assert [t["agent"] for t in tasks] == ["FAXINA", "JARVIS"] and len(tasks) == 2
    assert len(plan_team("pesquisa gatos e cachorros", AGENTS, None, ROUTE)) == 1  # "e" sem verbo não divide


def test_plan_with_llm_validates_agents_and_limits_to_four():
    items = [{"agent": a, "title": f"t{i}"} for i, a in enumerate(["EDITH", "GRANDE SABIO", "inventado", "VISAO", "PULSO", "FAXINA", "ESCUDO"])]
    goal = "faça um trabalho grande com muitas etapas que precisa da equipe inteira trabalhando junto hoje"
    tasks = plan_team(goal, AGENTS, lambda s, p: json.dumps(items), ROUTE)
    assert [t["agent"] for t in tasks] == ["EDITH", "VISAO", "PULSO", "FAXINA"]  # sem o Sábio, sem inventado, no máximo 4


def test_bad_llm_answer_falls_back_to_rules():
    goal = "limpa tudo e confere o código de todo o projeto com calma porque preciso entregar hoje à noite"
    tasks = plan_team(goal, AGENTS, lambda s, p: "isso nao e json", ROUTE)
    assert tasks and all(t["agent"] in AGENTS for t in tasks)


def test_team_action_creates_cards_and_launches_each(tmp_path, monkeypatch):
    monkeypatch.setattr(kb, "_KANBAN", Kanban(tmp_path / "k.json"))
    started = []
    tool.set_goal_launcher(lambda agent, task, card=None: started.append((agent, task, card)) or {"ok": True, "message": "ok"})
    posts = []
    fake = type("C", (), {"board": type("B", (), {"post": lambda self, *a, **k: posts.append(a)})(), "route": staticmethod(ROUTE)})()
    monkeypatch.setattr(tool, "crew", lambda: fake)
    try:
        out = tool.ias_stark({"action": "equipe", "text": "limpa meus downloads e confere o código do projeto"})
        assert out["ok"] and len(started) == 2 and all(card for _, _, card in started)
        assert [c["status"] for c in kb.kanban().cards(batch=out["batch"])] == ["doing", "doing"]
        assert tool.ias_stark({"action": "quadro"})["quadro"]["doing"]
        tool.set_goal_launcher(lambda agent, task, card=None: {"ok": False, "message": "limite"})
        again = tool.ias_stark({"action": "equipe", "text": "limpa tudo"})
        assert not again["ok"] and kb.kanban().cards("failed")
    finally:
        tool.set_goal_launcher(None)


def test_chamar_agente_sends_jarvis_tasks_to_the_team(monkeypatch):
    seen = []
    monkeypatch.setattr(tool, "ias_stark", lambda p, player=None: seen.append(p["action"]) or {"ok": True, "message": "ok"})
    tool.set_goal_launcher(lambda agent, task, card=None: {"ok": True})
    try:
        tool.chamar_agente({"agent": "jarvis", "text": "pesquisa notebooks e limpa o desktop"})
        tool.chamar_agente({"agent": "faxina", "text": "limpa o desktop"})
    finally:
        tool.set_goal_launcher(None)
    assert seen == ["equipe", "delegate"]
