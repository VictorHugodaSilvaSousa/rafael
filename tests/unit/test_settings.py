from __future__ import annotations

from pathlib import Path

import pytest

from rafael.config.profiles import PermissionProfile
from rafael.config.settings import is_loopback, load_settings
from rafael.core.errors import ConfigError


def _fake_key() -> str:
    return "sk-" + "Z9" * 15


def test_defaults_are_safe(tmp_path: Path) -> None:
    s = load_settings(_env_file=None, data_dir=tmp_path)
    assert s.host == "127.0.0.1"
    assert s.allow_lan is False
    assert s.tls_enabled is False
    assert s.llm_provider == "mock"
    assert s.permission_profile is PermissionProfile.STRICT
    assert s.log_message_content is False


@pytest.mark.parametrize("host", ["127.0.0.1", "::1", "localhost", "127.0.0.2"])
def test_loopback_hosts_accepted(host: str, tmp_path: Path) -> None:
    assert load_settings(_env_file=None, data_dir=tmp_path, host=host).host == host


@pytest.mark.parametrize("host", ["0.0.0.0", "192.168.0.10", "::", "meu-pc.local"])
def test_lan_host_without_opt_in_is_rejected(host: str, tmp_path: Path) -> None:
    assert not is_loopback(host)
    with pytest.raises(ConfigError, match="ALLOW_LAN"):
        load_settings(_env_file=None, data_dir=tmp_path, host=host)


def test_lan_opt_in_without_tls_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="TLS"):
        load_settings(_env_file=None, data_dir=tmp_path, host="0.0.0.0", allow_lan=True)


def test_lan_with_missing_tls_files_is_rejected(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="TLS"):
        load_settings(
            _env_file=None, data_dir=tmp_path, host="0.0.0.0", allow_lan=True,
            tls_certfile=tmp_path / "nope.crt", tls_keyfile=tmp_path / "nope.key",
        )


def test_lan_with_tls_files_is_accepted(tmp_path: Path) -> None:
    cert, key = tmp_path / "c.pem", tmp_path / "k.pem"
    cert.write_text("x")
    key.write_text("x")
    s = load_settings(
        _env_file=None, data_dir=tmp_path, host="0.0.0.0", allow_lan=True,
        tls_certfile=cert, tls_keyfile=key,
    )
    assert s.tls_enabled


def test_secret_never_appears_in_repr(tmp_path: Path) -> None:
    key = _fake_key()
    s = load_settings(_env_file=None, data_dir=tmp_path, llm_api_key=key)
    assert key not in repr(s)
    assert key not in str(s.model_dump())


def test_config_error_does_not_echo_input_values(tmp_path: Path) -> None:
    key = _fake_key()
    with pytest.raises(ConfigError) as info:
        load_settings(_env_file=None, data_dir=tmp_path, port=key)
    err = info.value
    assert key not in str(err)
    assert key not in err.public_message
    assert "port" in err.public_message


def test_file_roots_from_env_json(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    monkeypatch.setenv("RAFAEL_FILE_ROOTS", f'{{"documentos": "{docs.as_posix()}"}}')
    s = load_settings(_env_file=None, data_dir=tmp_path / "data")
    assert s.file_roots == {"documentos": docs}


@pytest.mark.parametrize(
    ("roots", "message"),
    [
        ({"Docs Pessoais": "/x"}, "nome"),
        ({"docs": "relativo/pasta"}, "absoluto"),
    ],
)
def test_file_roots_validation(tmp_path: Path, roots: dict[str, str], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        load_settings(_env_file=None, data_dir=tmp_path / "data", file_roots=roots)


def test_file_root_cannot_contain_rafael_data(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="dados internos"):
        load_settings(_env_file=None, data_dir=tmp_path / "home" / "Rafael",
                      file_roots={"home": tmp_path / "home"})


def test_ollama_defaults(tmp_path: Path) -> None:
    s = load_settings(_env_file=None, data_dir=tmp_path, llm_provider="ollama")
    assert s.effective_llm_base_url == "http://127.0.0.1:11434/v1"
    assert s.effective_llm_model == "qwen2.5:3b"
    custom = load_settings(_env_file=None, data_dir=tmp_path, llm_provider="ollama",
                           llm_model="qwen2.5:7b")
    assert custom.effective_llm_model == "qwen2.5:7b"
    assert load_settings(_env_file=None, data_dir=tmp_path).effective_llm_model is None


def test_env_vars_are_read(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("RAFAEL_PORT", "9999")
    monkeypatch.setenv("RAFAEL_PERMISSION_PROFILE", "balanced")
    s = load_settings(_env_file=None, data_dir=tmp_path)
    assert s.port == 9999
    assert s.permission_profile is PermissionProfile.BALANCED
