"""Aponta a configuração do Rafael para um arquivo de teste.

Desde a v16x as funções de config moram em ``core.live_runtime_config``; trocar só
``main.API_CONFIG_PATH`` (uma cópia do valor) não tinha efeito, e os testes liam o
``config/api_keys.json`` REAL do usuário (inclusive a chave do Gemini).
"""

from __future__ import annotations

from pathlib import Path

import pytest


RUNTIME_SOURCES = ("main.py", "core/live_runtime_config.py", "core/tool_router.py")


def runtime_source(root: Path) -> str:
    """Código de execução do Rafael. Desde a v161, partes do main.py foram extraídas para
    core/live_runtime_config.py e core/tool_router.py (main importa tudo de volta)."""
    return "\n".join((Path(root) / name).read_text(encoding="utf-8")
                     for name in RUNTIME_SOURCES)


def point_config(monkeypatch: pytest.MonkeyPatch, path: Path) -> None:
    import core.live_runtime_config as runtime_config

    monkeypatch.setattr(runtime_config, "API_CONFIG_PATH", Path(path))
    try:
        import main
    except Exception:  # noqa: BLE001 - main exige PyQt/áudio; sem ele basta o módulo de config
        main = None
    if main is not None:
        monkeypatch.setattr(main, "API_CONFIG_PATH", Path(path), raising=False)
    snapshot = runtime_config._CONFIG_SNAPSHOT
    monkeypatch.setitem(snapshot, "mtime_ns", None)
    monkeypatch.setitem(snapshot, "data", {})
    try:
        import core.llm_client as llm_client
    except Exception:  # noqa: BLE001
        return
    monkeypatch.setattr(llm_client, "CONFIG_PATH", Path(path), raising=False)
    monkeypatch.setattr(llm_client, "_CONFIG_CACHE", None, raising=False)
    monkeypatch.setattr(llm_client, "_CONFIG_CACHE_KEY", None, raising=False)
