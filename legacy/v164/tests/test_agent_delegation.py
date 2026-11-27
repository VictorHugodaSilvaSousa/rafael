"""Agentes assumem tarefas de verdade (sem rodar nada real: o lançador é de mentira)."""
from actions import ias_stark as tool


def test_looks_like_task():
    assert tool.looks_like_task("Pesquisa preço de notebook")
    assert tool.looks_like_task("jarvis, organiza minha pasta de downloads")
    assert not tool.looks_like_task("como está o sistema?")
    assert not tool.looks_like_task("o que você acha disso")
    assert not tool.looks_like_task("")


def test_chamar_agente_delegates_tasks_and_talks_otherwise(monkeypatch):
    started = []
    monkeypatch.setattr(tool, "crew", lambda: type("C", (), {"board": type("B", (), {"post": lambda *a, **k: None})()})())
    tool.set_goal_launcher(lambda agent, task: started.append((agent, task)) or {"ok": True, "message": "ok"})
    try:
        out = tool.chamar_agente({"agent": "faxina", "text": "limpa meus downloads"})
        assert out["ok"] and started == [("FAXINA", "limpa meus downloads")] and "instruction" in out
    finally:
        tool.set_goal_launcher(None)


def test_delegate_without_launcher_or_task_fails_cleanly():
    tool.set_goal_launcher(None)
    assert tool.ias_stark({"action": "delegate", "agent": "JARVIS", "text": "faz algo"})["ok"] is False
    assert tool.ias_stark({"action": "delegate", "agent": "JARVIS", "text": " "})["ok"] is False
    assert tool.ias_stark({"action": "delegate", "agent": "XIS", "text": "faz"})["ok"] is False
