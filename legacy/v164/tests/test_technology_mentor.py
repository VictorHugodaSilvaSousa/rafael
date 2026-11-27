from pathlib import Path

from actions import technology_mentor as module
from actions.technology_mentor import technology_mentor


def test_local_knowledge_base_loads_with_broad_coverage():
    topics = module._load_topics()
    assert len(topics) >= 15
    ids = {topic["id"] for topic in topics}
    assert {"logic", "python", "git", "github", "security", "game-development"} <= ids


def test_teach_git_returns_local_content_without_network(monkeypatch):
    def fail_network(*args, **kwargs):
        raise AssertionError("a consulta local padrão não deve chamar a rede")

    monkeypatch.setattr(module, "_local_llm_ready", fail_network)
    result = technology_mentor({"mode": "teach", "topic": "commits e branches no Git"})
    assert "Git" in result
    assert "Conhecimentos centrais" in result
    assert "não substitui" in result


def test_git_and_github_modes_route_to_expected_topics():
    git_result = technology_mentor({"mode": "git", "topic": "como resolver conflito"})
    github_result = technology_mentor({"mode": "github", "topic": "pull request e Actions"})
    assert "Git" in git_result
    assert "GitHub" in github_result
    assert "segredos" in github_result.lower()


def test_aliases_compare_roadmap_and_snippet_work():
    assert "Roteiro de aprendizagem" in technology_mentor({"mode": "study", "topic": "Python"})
    assert "Exemplo mínimo" in technology_mentor({"mode": "snippet", "topic": "validação", "language": "python"})
    comparison = technology_mentor({
        "mode": "compare",
        "approach_a": "Python",
        "approach_b": "JavaScript",
    })
    assert "Comparação" in comparison
    assert "Python" in comparison
    assert "JavaScript" in comparison


def test_overview_is_local_and_has_categories():
    result = technology_mentor({"mode": "overview"})
    assert "Mapa de conhecimento" in result
    assert "linguagens" in result
    assert "versionamento" in result


def test_unknown_topic_is_honest_and_does_not_invent_answer():
    result = technology_mentor({"mode": "search", "topic": "tecnologia_inexistente_xyz"})
    assert "Não encontrei" in result
    assert len(result) <= module._MAX_OUTPUT_CHARS


def test_invalid_mode_is_rejected():
    result = technology_mentor({"mode": "execute", "topic": "qualquer coisa"})
    assert "Modo inválido" in result


def test_income_mode_delegates_to_light_local_advisor():
    result = technology_mentor({"mode": "income", "topic": "YouTube"})
    assert "YouTube" in result
    assert "Não sou consultor financeiro licenciado" in result


def test_quiz_adaptive_mode_uses_declared_level():
    result = technology_mentor({"mode": "quiz_adaptive", "topic": "ações", "level": "intermediário", "progress": 1})
    assert "Quiz adaptativo" in result
    assert "nível: **intermediário**" in result
    assert "questão 2" in result


def test_module_does_not_expose_mutating_operations():
    source = Path(module.__file__).read_text(encoding="utf-8")
    assert "subprocess" not in source
    assert "os.system" not in source
    assert "shell=True" not in source
    assert "write_text" not in source
