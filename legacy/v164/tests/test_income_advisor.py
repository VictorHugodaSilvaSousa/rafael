from pathlib import Path

from actions import income_advisor as module
from actions.income_advisor import income_advisor


def test_local_income_guidance_is_light_and_contains_disclaimer():
    result = income_advisor({"action": "guide_income", "topic": "YouTube"})
    assert "YouTube" in result
    assert "Não sou consultor financeiro licenciado" in result
    assert "Fontes de referência" in result


def test_investment_guidance_is_read_only_and_cites_local_sources():
    result = income_advisor({"action": "guide_investments", "topic": "renda fixa"})
    assert "Renda fixa" in result
    assert "Tesouro Direto" in result
    assert "garantia de retorno" in result
    assert "ordens" not in result.lower()


def test_research_is_only_called_when_explicitly_requested(monkeypatch):
    calls = []

    def fake_search(parameters, player=None):
        calls.append(parameters)
        return "Fonte atual: https://example.org/fonte"

    import actions.web_search as web_search_module
    monkeypatch.setattr(web_search_module, "web_search", fake_search)
    local = income_advisor({"action": "guide_income", "topic": "YouTube"})
    assert calls == []
    assert "YouTube" in local

    result = income_advisor({"action": "research", "query": "regras atuais de monetização no YouTube"})
    assert calls == [{"mode": "research", "query": "regras atuais de monetização no YouTube"}]
    assert "Data de referência" in result
    assert "Fonte atual" in result
    assert "Não sou consultor financeiro licenciado" in result


def test_adaptive_quiz_changes_level_and_can_grade_answer():
    beginner = income_advisor({"action": "quiz_adaptive", "kind": "investments", "topic": "renda fixa", "level": "iniciante"})
    advanced = income_advisor({"action": "quiz_adaptive", "kind": "investments", "topic": "renda fixa", "level": "avançado", "progress": 2})
    graded = income_advisor({
        "action": "quiz_adaptive",
        "kind": "investments",
        "topic": "renda fixa",
        "level": "iniciante",
        "answer": "Meu objetivo tem prazo e eu preciso avaliar o risco e a liquidez.",
    })
    assert "nível: **iniciante**" in beginner
    assert "nível: **avançado**" in advanced
    assert "questão 3" in advanced
    assert "Resultado indicativo" in graded
    assert "risco" in graded.lower()


def test_compare_requires_two_options_and_never_places_orders():
    result = income_advisor({"action": "compare", "approach_a": "ações", "approach_b": "renda fixa"})
    assert "Comparação informativa" in result
    assert "Não sou consultor financeiro licenciado" in result
    assert "ordem" not in result.lower()
    assert "ações" in result.lower()
    assert "renda fixa" in result.lower()


def test_module_is_bounded_and_does_not_execute_commands():
    source = Path(module.__file__).read_text(encoding="utf-8")
    assert "subprocess" not in source
    assert "os.system" not in source
    assert "shell=True" not in source
    assert "place_order" not in source
    assert "subprocess.run" not in source
    assert "os.remove" not in source
    assert module._MAX_OUTPUT_CHARS > 0
