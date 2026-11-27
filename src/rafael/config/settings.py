"""Configuração carregada de variáveis de ambiente (prefixo ``RAFAEL_``) e ``.env``.

Regras de rede aplicadas na validação, ou seja, o processo nem inicia se violadas:

- padrão: escuta apenas em loopback;
- fora do loopback: exige ``RAFAEL_ALLOW_LAN=true`` **e** certificado/chave TLS existentes.
  Não existe fallback de HTTPS para HTTP.
"""

from __future__ import annotations

import ipaddress
import os
import re
import sys
from pathlib import Path
from typing import Any, Literal

from pydantic import Field, SecretStr, ValidationError, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from rafael.config.profiles import PermissionProfile
from rafael.core.errors import ConfigError

_LOOPBACK_NAMES = frozenset({"localhost"})
OLLAMA_DEFAULT_URL = "http://127.0.0.1:11434/v1"
OLLAMA_DEFAULT_MODEL = "qwen2.5:3b"
USER_CONFIG_NAME = "rafael.env"
_CONTACT_NAME = re.compile(r"[a-z][a-z0-9_]{0,31}")
_EMAIL = re.compile(r"[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[A-Za-z]{2,}")
_DISCORD_WEBHOOK = re.compile(
    r"https://(?:discord\.com|discordapp\.com)/api/webhooks/\d{5,25}/[A-Za-z0-9_-]{20,100}")


def default_data_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
        if base:
            return Path(base) / "Rafael"
        return Path.home() / "AppData" / "Local" / "Rafael"
    xdg = os.environ.get("XDG_DATA_HOME")
    return (Path(xdg) if xdg else Path.home() / ".local" / "share") / "rafael"


def is_loopback(host: str) -> bool:
    if host.lower() in _LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Settings(BaseSettings):
    # Ordem (o último vence): <dados>\rafael.env (instalação), .env (desenvolvimento),
    # variáveis de ambiente.
    model_config = SettingsConfigDict(
        env_prefix="RAFAEL_",
        env_file=(default_data_dir() / USER_CONFIG_NAME, ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    env: Literal["dev", "test", "prod"] = "dev"
    data_dir: Path = Field(default_factory=default_data_dir)

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    log_message_content: bool = False

    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)
    allow_lan: bool = False
    tls_certfile: Path | None = None
    tls_keyfile: Path | None = None

    rate_limit_per_minute: int = Field(default=120, ge=10, le=10_000)
    login_attempts_per_minute: int = Field(default=5, ge=1, le=60)

    chat_max_steps: int = Field(default=4, ge=1, le=10)
    # Conversas mais antigas que isso são apagadas automaticamente.
    chat_retention_days: int = Field(default=90, ge=1, le=3650)
    # Tempo total de cada chamada ao modelo (inclui retries). Modelos locais em CPU são lentos.
    llm_timeout_seconds: float = Field(default=240, gt=0, le=900)
    llm_request_timeout_seconds: float = Field(default=180, gt=0, le=900)
    llm_max_retries: int = Field(default=2, ge=0, le=5)
    # Se o provider principal falhar: "none" mostra o erro; "mock" responde com o modo mock.
    llm_fallback: Literal["none", "mock"] = "none"

    permission_profile: PermissionProfile = PermissionProfile.STRICT
    session_ttl_minutes: int = Field(default=60, ge=1, le=24 * 60)
    approval_ttl_seconds: int = Field(default=300, ge=30, le=900)

    # Pastas que list_files pode ver: {"nome": "caminho"}. Vazio = nenhuma pasta liberada.
    # Ex.: RAFAEL_FILE_ROOTS={"documentos": "C:/Users/voce/Documents"}
    file_roots: dict[str, Path] = Field(default_factory=dict)

    # Voz local. O microfone é capturado pelo navegador (permissão + indicador visual).
    voice_enabled: bool = True
    stt_model: Literal["tiny", "base", "small", "medium"] = "base"
    stt_language: str = Field(default="pt", pattern=r"^[a-z]{2}$")
    stt_threads: int = Field(default=4, ge=1, le=32)
    stt_preload: bool = True  # carrega o modelo ao iniciar (evita espera na 1ª fala)
    voicestudio_url: str = "http://127.0.0.1:3900"

    # Ações sensíveis (Lixeira, desligar, abrir programas, mensagens). Sempre com aprovação.
    sensitive_actions_enabled: bool = True
    shutdown_delay_seconds: int = Field(default=60, ge=30, le=600)
    messages_per_hour: int = Field(default=20, ge=1, le=200)

    # E-mail (SMTP). A senha é segredo: use senha de app, nunca a senha principal.
    smtp_host: str | None = None
    smtp_port: int = Field(default=587, ge=1, le=65535)
    smtp_security: Literal["starttls", "ssl"] = "starttls"
    smtp_username: str | None = None
    smtp_password: SecretStr | None = None
    smtp_from: str | None = None
    email_contacts: dict[str, str] = Field(default_factory=dict)

    # Telegram (bot). Contatos = chat_id numérico de quem já falou com o bot.
    telegram_bot_token: SecretStr | None = None
    telegram_contacts: dict[str, str] = Field(default_factory=dict)

    # Discord: webhooks de canais (a URL do webhook é segredo).
    discord_webhooks: dict[str, SecretStr] = Field(default_factory=dict)

    # mock (sem modelo) | ollama (local) | openai_compatible (qualquer API compatível)
    llm_provider: Literal["mock", "ollama", "openai_compatible"] = "mock"
    llm_base_url: str | None = None
    llm_model: str | None = None
    llm_api_key: SecretStr | None = None

    @property
    def effective_llm_base_url(self) -> str | None:
        if self.llm_base_url:
            return self.llm_base_url
        return OLLAMA_DEFAULT_URL if self.llm_provider == "ollama" else None

    @property
    def effective_llm_model(self) -> str | None:
        if self.llm_model:
            return self.llm_model
        return OLLAMA_DEFAULT_MODEL if self.llm_provider == "ollama" else None

    @model_validator(mode="after")
    def _file_roots_policy(self) -> Settings:
        for name, path in self.file_roots.items():
            if not re.fullmatch(r"[a-z][a-z0-9_]{0,31}", name):
                raise ValueError(f"nome de pasta permitida inválido: {name!r} (use a-z, 0-9, _)")
            if not path.is_absolute():
                raise ValueError(f"pasta permitida '{name}' precisa de caminho absoluto")
            if path.resolve() == self.data_dir.resolve() or self.data_dir.resolve().is_relative_to(
                path.resolve()
            ):
                raise ValueError(
                    f"pasta permitida '{name}' contém os dados internos do Rafael (banco, sessões)"
                )
        return self

    @model_validator(mode="after")
    def _messaging_policy(self) -> Settings:
        groups: dict[str, dict[str, Any]] = {
            "EMAIL_CONTACTS": self.email_contacts,
            "TELEGRAM_CONTACTS": self.telegram_contacts,
            "DISCORD_WEBHOOKS": self.discord_webhooks,
        }
        for group, contacts in groups.items():
            for name in contacts:
                if not _CONTACT_NAME.fullmatch(name):
                    raise ValueError(f"RAFAEL_{group}: nome de contato inválido {name!r} "
                                     "(use a-z, 0-9, _)")
        for name, address in self.email_contacts.items():
            if not _EMAIL.fullmatch(address):
                raise ValueError(f"RAFAEL_EMAIL_CONTACTS: e-mail inválido para '{name}'")
        for name, chat_id in self.telegram_contacts.items():
            if not re.fullmatch(r"-?\d{1,20}|@[A-Za-z0-9_]{5,32}", chat_id):
                raise ValueError(f"RAFAEL_TELEGRAM_CONTACTS: chat_id inválido para '{name}'")
        for name, url in self.discord_webhooks.items():
            if not _DISCORD_WEBHOOK.fullmatch(url.get_secret_value()):
                raise ValueError(f"RAFAEL_DISCORD_WEBHOOKS: '{name}' não é uma URL de webhook "
                                 "do Discord (https://discord.com/api/webhooks/...)")
        if self.email_contacts and not (self.smtp_host and self.smtp_from):
            raise ValueError("RAFAEL_EMAIL_CONTACTS exige RAFAEL_SMTP_HOST e RAFAEL_SMTP_FROM")
        if self.smtp_from and not _EMAIL.fullmatch(self.smtp_from):
            raise ValueError("RAFAEL_SMTP_FROM não é um e-mail válido")
        if self.telegram_contacts and self.telegram_bot_token is None:
            raise ValueError("RAFAEL_TELEGRAM_CONTACTS exige RAFAEL_TELEGRAM_BOT_TOKEN")
        return self

    @model_validator(mode="after")
    def _network_policy(self) -> Settings:
        if is_loopback(self.host):
            return self
        if not self.allow_lan:
            raise ValueError(
                "host fora do loopback exige RAFAEL_ALLOW_LAN=true (exposição na rede é opt-in)"
            )
        if self.tls_certfile is None or self.tls_keyfile is None:
            raise ValueError("modo LAN exige RAFAEL_TLS_CERTFILE e RAFAEL_TLS_KEYFILE")
        for path in (self.tls_certfile, self.tls_keyfile):
            if not path.is_file():
                raise ValueError(f"arquivo TLS não encontrado: {path.name}")
        return self

    @property
    def tls_enabled(self) -> bool:
        return self.tls_certfile is not None and self.tls_keyfile is not None

    @property
    def allowed_hosts(self) -> list[str]:
        """Valores aceitos no cabeçalho Host (proteção contra DNS rebinding)."""
        hosts = ["127.0.0.1", "localhost", "::1", "[::1]"]
        if self.host not in hosts:
            hosts.append(self.host)
        return hosts

    @property
    def allowed_origins(self) -> set[str]:
        scheme = "https" if self.tls_enabled else "http"
        return {f"{scheme}://{h}:{self.port}" for h in self.allowed_hosts if h != "::1"}

    @property
    def database_path(self) -> Path:
        return self.data_dir / "rafael.db"


def load_settings(**overrides: Any) -> Settings:
    """Carrega a configuração e converte erros em ``ConfigError`` sem valores de entrada.

    A mensagem padrão do Pydantic inclui ``input_value``, o que vazaria segredos
    passados por engano a um campo errado.
    """
    try:
        return Settings(**overrides)
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(part) for part in err['loc']) or 'settings'}: {err['msg']}"
            for err in exc.errors(include_input=False, include_url=False)
        )
        raise ConfigError(problems, public_message=f"Configuração inválida: {problems}") from None
