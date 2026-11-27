import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from actions.agent_orchestrator import execute_parallel, execute_graph, plan, list_capabilities


def test_parallel_safe_actions():
    result = execute_parallel([
        {"id": "policy", "action": "resource_policy", "params": {"cpu": 20, "memory": 30}},
        {"id": "plan", "action": "plan", "params": {"goal": "analisar pdf e planilha"}},
    ], max_workers=2)
    assert result["task_count"] == 2
    assert set(result["results"]) == {"policy", "plan"}
    assert result["results"]["policy"]["ok"] is True


def test_graph_dependency_waves():
    result = execute_graph([
        {"id": "a", "action": "resource_policy", "params": {"cpu": 10, "memory": 20}},
        {"id": "b", "action": "plan", "params": {"goal": "pesquisar e criar relatório"}, "depends_on": ["a"]},
    ], max_workers=2)
    assert result["ok"] is True
    assert result["waves"] == 2
    assert result["results"]["b"]["ok"] is True


def test_graph_cycle_is_rejected():
    result = execute_graph([
        {"id": "a", "action": "resource_policy", "depends_on": ["b"]},
        {"id": "b", "action": "resource_policy", "depends_on": ["a"]},
    ])
    assert result["ok"] is False
    assert "Ciclo" in result["message"]


def test_capability_count_increased():
    result = list_capabilities()
    assert result["ok"] is True
    assert "parallel_reasoning_orchestrator" in result["capabilities"]
    assert "task_state_graph" in result["capabilities"]
