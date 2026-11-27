import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_sqlglot_validates_and_transpiles():
    pytest.importorskip("sqlglot")
    from actions.database_expert import database_expert

    bad = database_expert({"action": "validate", "topic": "SELECT id FROM t WHERE (a = 1"})
    assert any("sintaxe" in issue for issue in bad["issues"])
    assert database_expert({"action": "validate", "topic": "SELECT id FROM t WHERE a = 1"})["issues"] == []
    out = database_expert({"action": "transpile", "topic": "SELECT TOP 5 nome FROM alunos",
                           "dialect": "sqlserver", "target_dialect": "postgresql"})
    assert "LIMIT 5" in out["sql"]


def test_ruff_reports_python_problems():
    pytest.importorskip("ruff")
    from actions.programming_mentor import _python_static_report

    report = _python_static_report("import os\ndef f():\n    return y\n")
    assert "F401" in report and "F821" in report


def test_ruff_missing_is_silent(monkeypatch):
    import subprocess
    from actions import programming_mentor

    fake = subprocess.CompletedProcess([], 1 + 1, stdout="", stderr="No module named ruff")
    monkeypatch.setattr(subprocess, "run", lambda *a, **k: fake)
    assert programming_mentor._ruff_report("x = 1\n") == ""


@pytest.mark.parametrize("url", ["http://127.0.0.1/", "http://localhost:8080/", "file:///C:/x", "ftp://x.com"])
def test_read_url_blocks_local_and_non_http(url):
    from actions.web_search import _read_url

    out = _read_url(url)
    assert out.startswith(("Por segurança", "Informe"))
