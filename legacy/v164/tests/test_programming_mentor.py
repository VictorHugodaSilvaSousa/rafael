from config_helpers import runtime_source
from pathlib import Path

import pytest

from actions.programming_mentor import programming_mentor


ROOT = Path(__file__).resolve().parents[1]


def test_teach_fallback_is_didactic_and_read_only(monkeypatch):
    monkeypatch.setattr("actions.programming_mentor._local_llm_ready", lambda: False)
    result = programming_mentor({"mode": "teach", "topic": "listas", "language": "python"})
    assert "Aula" in result
    assert "caso-limite" in result


def test_review_reports_python_syntax_error(monkeypatch):
    monkeypatch.setattr("actions.programming_mentor._local_llm_ready", lambda: False)
    result = programming_mentor({"mode": "review", "code": "def broken(:\n  pass"})
    assert "Sintaxe Python inválida" in result


def test_debug_preserves_error_without_claiming_execution(monkeypatch):
    monkeypatch.setattr("actions.programming_mentor._local_llm_ready", lambda: False)
    result = programming_mentor({"mode": "debug", "topic": "login", "error": "KeyError: user"})
    assert "KeyError: user" in result
    assert "Não afirmarei que o problema foi corrigido" in result


def test_quiz_mode_creates_progressive_exercise(monkeypatch):
    monkeypatch.setattr("actions.programming_mentor._local_llm_ready", lambda: False)
    result = programming_mentor({"mode": "exercise", "topic": "funções"})
    assert "Exercício" in result
    assert "casos-limite" in result


def test_unknown_mode_is_rejected():
    result = programming_mentor({"mode": "execute"})
    assert "Modo inválido" in result


@pytest.mark.parametrize("mode, marker", [("compare", "Comparação"), ("roadmap", "Roteiro"), ("snippet", "Exemplo mínimo")])
def test_extended_mentor_modes_have_safe_fallback(monkeypatch, mode, marker):
    monkeypatch.setattr("actions.programming_mentor._local_llm_ready", lambda: False)
    result = programming_mentor({"mode": mode, "topic": "estruturas de dados"})
    assert marker in result
    assert "não foi executado" in result or "não inventar" in result or "critério" in result


def test_sensitive_file_is_not_read(tmp_path):
    secret = tmp_path / "api_keys.json"
    secret.write_text('{"gemini_api_key":"secret"}', encoding="utf-8")
    result = programming_mentor({"mode": "review", "file_path": str(secret)})
    assert "não vou ler arquivos" in result
    assert "secret" not in result


def test_file_outside_home_is_not_read(tmp_path, monkeypatch):
    # No Windows o tmp_path fica DENTRO da pasta do usuário (AppData\Local\Temp);
    # a "home" do teste passa a ser uma subpasta que não contém o arquivo.
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: fake_home))
    source = tmp_path / "example.py"
    source.write_text("print('hello')", encoding="utf-8")
    result = programming_mentor({"mode": "review", "file_path": str(source)})
    assert "só lê arquivos dentro da pasta do usuário" in result


def test_mentor_catalog_and_dispatcher_are_exposed():
    main_text = runtime_source(ROOT)
    assert '"name": "programming_mentor"' in main_text
    assert 'elif name == "programming_mentor":' in main_text
    assert "from actions.programming_mentor import programming_mentor" in main_text
