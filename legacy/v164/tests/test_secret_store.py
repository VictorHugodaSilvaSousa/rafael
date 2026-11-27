"""Chave do Gemini no cofre do Windows: migração conferida, ordem de leitura, sem vazamento."""
import json

import pytest

from core import secret_store as vault

KEY = "AQ.chave-de-teste-1234567890"


@pytest.fixture()
def config(tmp_path):
    path = tmp_path / "api_keys.json"
    path.write_text(json.dumps({"gemini_api_key": KEY, "llm_model": "qwen2.5:3b"}), encoding="utf-8")
    return path


def test_migration_moves_key_out_of_the_file(config):
    result = vault.migrate_file_secrets(config)
    data = json.loads(config.read_text(encoding="utf-8"))
    assert result["moved"] == ["gemini_api_key"]
    assert data["gemini_api_key"] == "" and data["_secrets_in_vault"] == ["gemini_api_key"]
    assert data["llm_model"] == "qwen2.5:3b"  # resto da configuração intacto
    assert KEY not in config.read_text(encoding="utf-8")
    assert vault.gemini_api_key(config) == KEY


def test_migration_keeps_file_when_vault_fails(config, monkeypatch):
    class Broken(vault.MemoryBackend):
        def write(self, name, value):
            raise OSError(5, "acesso negado")

    monkeypatch.setattr(vault, "_backend", Broken())
    result = vault.migrate_file_secrets(config)
    assert result["failed"] == ["gemini_api_key"]
    assert json.loads(config.read_text(encoding="utf-8"))["gemini_api_key"] == KEY


def test_migration_keeps_file_when_readback_differs(config, monkeypatch):
    class Lossy(vault.MemoryBackend):
        def read(self, name):
            return "outra-coisa"

    monkeypatch.setattr(vault, "_backend", Lossy())
    assert vault.migrate_file_secrets(config)["failed"] == ["gemini_api_key"]
    assert json.loads(config.read_text(encoding="utf-8"))["gemini_api_key"] == KEY


def test_migration_without_vault_is_a_no_op(config, monkeypatch):
    monkeypatch.setattr(vault, "_backend", None)
    monkeypatch.setattr(vault.sys, "platform", "linux")
    assert vault.migrate_file_secrets(config) == {"moved": [], "failed": ["gemini_api_key"], "vault": False}
    assert vault.gemini_api_key(config) == KEY  # continua funcionando pelo arquivo


def test_placeholder_and_empty_are_not_secrets(tmp_path):
    path = tmp_path / "api_keys.json"
    path.write_text(json.dumps({"gemini_api_key": "COLE_SUA_CHAVE_GEMINI_AQUI"}), encoding="utf-8")
    assert vault.migrate_file_secrets(path)["moved"] == []
    assert vault.gemini_api_key(path) == ""
    assert vault.store_secret("gemini_api_key", "") is False


def test_lookup_order_env_then_vault_then_file(config, monkeypatch):
    vault.store_secret("gemini_api_key", "do-cofre")
    assert vault.gemini_api_key(config) == "do-cofre"
    monkeypatch.setenv("GEMINI_API_KEY", "do-ambiente")
    assert vault.gemini_api_key(config) == "do-ambiente"


def test_runtime_and_ui_see_vaulted_key(config, monkeypatch):
    import main
    import ui
    from config_helpers import point_config

    vault.migrate_file_secrets(config)
    point_config(monkeypatch, config)
    assert main._get_api_key() == KEY
    assert main._key_diagnostics()["vault_key_present"] is True
    cfg = json.loads(config.read_text(encoding="utf-8"))
    cfg.update({"os_system": "windows", "llm_provider": "nenhum"})
    assert ui._config_ready(cfg) is True  # não reabre a tela de configuração


def test_action_readers_use_the_vault(config, monkeypatch):
    from actions import code_helper, web_search, youtube_video

    vault.migrate_file_secrets(config)
    monkeypatch.setattr(code_helper, "API_CONFIG_PATH", config)
    monkeypatch.setattr(web_search, "API_CONFIG_PATH", config)
    assert code_helper._get_api_key() == KEY
    assert web_search._get_api_key() == KEY
    assert youtube_video._get_api_key() == KEY


def test_read_errors_are_not_fatal(monkeypatch, capsys):
    class Failing(vault.MemoryBackend):
        def read(self, name):
            raise OSError(1312, "sessão")

    monkeypatch.setattr(vault, "_backend", Failing())
    assert vault.get_secret("gemini_api_key") == ""
    assert KEY not in capsys.readouterr().out


def test_no_reader_opens_the_key_from_json_directly():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    offenders = []
    for path in list(root.glob("actions/*.py")) + list(root.glob("core/*.py")) + [root / "dashboard/server.py"]:
        text = path.read_text(encoding="utf-8")
        if '["gemini_api_key"]' in text or '.get("gemini_api_key"' in text:
            if path.name not in {"secret_store.py", "live_runtime_config.py"}:
                offenders.append(path.name)
    assert offenders == []
