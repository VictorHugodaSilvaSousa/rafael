"""Proteção global dos testes do v164.

Nenhum teste pode bloquear a sessão, apagar as telas, suspender, desligar ou fazer logoff do
PC de verdade. Antes desta guarda, ``test_guardian_panic_keeps_manual_lock_path`` chamava
``LockWorkStation`` e ``SendMessageW(HWND_BROADCAST, SC_MONITORPOWER)`` reais, apagava as
telas, trancava o Windows e travava a suíte. Qualquer chamada dessas agora falha o teste.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
# Dados reais do usuário que vários módulos gravam direto (alertas, sessões, inventários).
_PROTECTED_DIRS = ("memory", "config", "knowledge")


@pytest.fixture(autouse=True)
def _isolated_config(monkeypatch: pytest.MonkeyPatch,
                     tmp_path_factory: pytest.TempPathFactory) -> None:
    """Todo teste começa com uma config vazia e temporária e a pasta atual temporária.

    Sem isso, os testes liam o config/api_keys.json real (a chave do Gemini aparecia em
    mensagens de falha) e o perfil de desempenho real do usuário.
    """
    from config_helpers import point_config

    # Pasta própria (não o tmp_path do teste, que alguns testes esperam vazio).
    tmp_path = tmp_path_factory.mktemp("config_isolada")
    config = tmp_path / "config" / "api_keys.json"
    config.parent.mkdir(parents=True, exist_ok=True)
    config.write_text("{}", encoding="utf-8")
    point_config(monkeypatch, config)
    # _get_api_key também lê variáveis de ambiente e ./config/api_keys.json (Path.cwd()).
    for name in ("GEMINI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(Path, "cwd", classmethod(lambda cls: tmp_path))
    # Teste nunca lê nem grava no Gerenciador de Credenciais real do Windows.
    from core import secret_store
    monkeypatch.setattr(secret_store, "_backend", secret_store.MemoryBackend())
    # Em falha de conexão o cliente tenta abrir "ollama serve"; teste nunca inicia processo.
    monkeypatch.setattr("core.llm_client.ensure_ollama_running", lambda *a, **k: False)


_SNAPSHOT: dict[str, Path] = {}


@pytest.fixture(autouse=True)
def _isolated_personalization(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Tema, posição da ilha e modo de energia dos testes ficam numa pasta temporária (nunca os ajustes reais da pessoa)."""
    from core import theme

    monkeypatch.setattr(theme, "PREFS_PATH", tmp_path / "personalizacao.json")


def pytest_sessionstart(session: pytest.Session) -> None:
    """Foto de memory/, config/ e knowledge/ ANTES da coleta (que já importa os módulos).

    Antes disto os testes acrescentavam lixo (ex.: alertas "TESTE.LOCAL", sessões de
    pytest) aos dados reais do usuário. Agora nada que um teste grave ali sobrevive.
    """
    import tempfile

    snapshot = Path(tempfile.mkdtemp(prefix="rafael_v164_dados_"))
    for name in _PROTECTED_DIRS:
        source = ROOT / name
        if source.is_dir():
            shutil.copytree(source, snapshot / name,
                            ignore=shutil.ignore_patterns("__pycache__"))
            _SNAPSHOT[name] = snapshot / name


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    """Restaura exatamente: remove o que os testes criaram e devolve o conteúdo original."""
    for name, saved in _SNAPSHOT.items():
        target = ROOT / name
        for path in sorted(target.rglob("*"), key=lambda p: -len(p.parts)):
            if "__pycache__" in path.parts:
                continue
            original = saved / path.relative_to(target)
            if path.is_file() and not original.exists():
                path.unlink()
            elif path.is_dir() and not original.exists() and not any(path.iterdir()):
                path.rmdir()
        shutil.copytree(saved, target, dirs_exist_ok=True)
    if _SNAPSHOT:
        shutil.rmtree(next(iter(_SNAPSHOT.values())).parent, ignore_errors=True)
    _SNAPSHOT.clear()

_BLOCKED_WIN32 = {
    "user32": ("LockWorkStation", "ExitWindowsEx", "SendMessageW", "SendMessageTimeoutW",
               "PostMessageW"),
    "advapi32": ("InitiateSystemShutdownW", "InitiateSystemShutdownExW",
                 "InitiateShutdownW"),
    "powrprof": ("SetSuspendState",),
}
_BLOCKED_COMMANDS = ("shutdown", "lockworkstation", "setsuspendstate", "logoff",
                     "rundll32", "loginctl", "pmset")


class RealSystemCallBlocked(AssertionError):
    pass


def _blocked(name: str):
    def fake(*args, **kwargs):
        raise RealSystemCallBlocked(f"teste tentou chamar {name} de verdade; use monkeypatch")
    return fake


@pytest.fixture(autouse=True)
def _no_real_power_or_lock(monkeypatch: pytest.MonkeyPatch) -> None:
    if sys.platform == "win32":
        import ctypes

        for dll_name, functions in _BLOCKED_WIN32.items():
            try:
                dll = getattr(ctypes.windll, dll_name)
            except OSError:
                continue
            for function in functions:
                monkeypatch.setattr(dll, function, _blocked(f"{dll_name}.{function}"),
                                    raising=False)

    original_popen = subprocess.Popen

    class GuardedPopen(original_popen):  # type: ignore[misc, valid-type]
        def __init__(self, args, *rest, **kwargs):
            text = " ".join(args) if isinstance(args, (list, tuple)) else str(args)
            if any(word in text.lower() for word in _BLOCKED_COMMANDS):
                raise RealSystemCallBlocked(f"teste tentou executar: {text[:120]}")
            super().__init__(args, *rest, **kwargs)

    monkeypatch.setattr(subprocess, "Popen", GuardedPopen)
