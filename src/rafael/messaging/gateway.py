"""Envio de mensagens por e-mail (SMTP), Telegram (bot) e Discord (webhook).

Regras:
- só para **contatos cadastrados** pelo usuário na configuração; o modelo escolhe pelo nome,
  nunca informa um endereço livre;
- **sem retry**: enviar é não idempotente, e repetir poderia duplicar a mensagem;
- limite de envios por hora (contador em memória, por usuário);
- segredos (senha SMTP, token do bot, URL do webhook) ficam só na configuração e são
  registrados no redator; mensagens de erro nunca incluem URL, corpo ou credenciais;
- Discord: ``allowed_mentions`` vazio, para que @everyone/@here/menções não notifiquem ninguém;
- e-mail: TLS obrigatório (STARTTLS ou SSL) com verificação de certificado.
"""

from __future__ import annotations

import asyncio
import smtplib
import ssl
from collections import defaultdict, deque
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from email.message import EmailMessage
from typing import Any, Literal

import httpx2 as httpx

from rafael.config.settings import Settings
from rafael.core.clock import Clock
from rafael.core.errors import ExternalServiceError, InputValidationError, RateLimitedError
from rafael.core.logging import get_logger

log = get_logger(__name__)

Channel = Literal["email", "telegram", "discord"]
CHANNEL_LABELS: dict[str, str] = {"email": "E-mail", "telegram": "Telegram",
                                  "discord": "Discord"}
SEND_TIMEOUT_SECONDS = 20.0
MAX_TEXT_CHARS = 2000

SmtpFactory = Callable[..., Any]


@dataclass(frozen=True, slots=True)
class Recipient:
    channel: Channel
    name: str
    display: str  # o que o humano vê na aprovação


class MessageGateway:
    def __init__(
        self,
        settings: Settings,
        clock: Clock,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        smtp_factory: SmtpFactory | None = None,
        smtp_ssl_factory: SmtpFactory | None = None,
    ) -> None:
        self._s = settings
        self._clock = clock
        self._transport = transport
        self._smtp = smtp_factory or smtplib.SMTP
        self._smtp_ssl = smtp_ssl_factory or smtplib.SMTP_SSL
        self._sent: dict[str, deque[datetime]] = defaultdict(deque)

    # ------------------------------------------------------------------ contatos
    def channels(self) -> dict[str, list[str]]:
        """Canais configurados e nomes de contatos (sem endereços)."""
        result: dict[str, list[str]] = {}
        if self._s.email_contacts:
            result["email"] = sorted(self._s.email_contacts)
        if self._s.telegram_contacts:
            result["telegram"] = sorted(self._s.telegram_contacts)
        if self._s.discord_webhooks:
            result["discord"] = sorted(self._s.discord_webhooks)
        return result

    def resolve(self, channel: Channel, name: str) -> Recipient:
        available = self.channels()
        if channel not in available:
            raise InputValidationError(
                f"canal {channel} não configurado",
                public_message=f"O canal {CHANNEL_LABELS[channel]} não está configurado "
                "(veja rafael.env).")
        if name not in available[channel]:
            raise InputValidationError(
                f"contato {name!r} desconhecido em {channel}",
                public_message=f"'{name}' não é um contato cadastrado em "
                f"{CHANNEL_LABELS[channel]}. Contatos: {', '.join(available[channel])}.")
        if channel == "email":
            display = f"{name} <{self._s.email_contacts[name]}>"
        elif channel == "telegram":
            display = f"{name} (chat {self._s.telegram_contacts[name]})"
        else:
            display = f"canal '{name}' (webhook)"
        return Recipient(channel, name, display)

    # ------------------------------------------------------------------ envio
    def _check_rate(self, user_id: str) -> None:
        now = self._clock.now()
        window = self._sent[user_id]
        while window and now - window[0] > timedelta(hours=1):
            window.popleft()
        if len(window) >= self._s.messages_per_hour:
            raise RateLimitedError(
                "limite de mensagens por hora",
                public_message=f"Limite de {self._s.messages_per_hour} mensagens por hora "
                "atingido.")

    async def send(self, user_id: str, recipient: Recipient, text: str,
                   subject: str | None = None) -> None:
        if not text.strip() or len(text) > MAX_TEXT_CHARS:
            raise InputValidationError("texto vazio ou longo demais")
        self._check_rate(user_id)
        if recipient.channel == "email":
            await self._send_email(recipient.name, subject or "Mensagem do Rafael", text)
        elif recipient.channel == "telegram":
            await self._send_telegram(recipient.name, text)
        else:
            await self._send_discord(recipient.name, text)
        self._sent[user_id].append(self._clock.now())
        log.info("message_sent", channel=recipient.channel, contact=recipient.name,
                 chars=len(text))

    async def _send_email(self, name: str, subject: str, text: str) -> None:
        if any(ch in subject for ch in "\r\n"):
            raise InputValidationError("quebra de linha no assunto")
        message = EmailMessage()
        message["From"] = self._s.smtp_from or ""
        message["To"] = self._s.email_contacts[name]
        message["Subject"] = subject[:150]
        message.set_content(text)
        await asyncio.to_thread(self._smtp_send, message)

    def _smtp_send(self, message: EmailMessage) -> None:
        context = ssl.create_default_context()
        host, port = self._s.smtp_host or "", self._s.smtp_port
        password = self._s.smtp_password.get_secret_value() if self._s.smtp_password else None
        try:
            if self._s.smtp_security == "ssl":
                server = self._smtp_ssl(host, port, timeout=SEND_TIMEOUT_SECONDS,
                                        context=context)
            else:
                server = self._smtp(host, port, timeout=SEND_TIMEOUT_SECONDS)
            with server:
                if self._s.smtp_security == "starttls":
                    server.starttls(context=context)
                if self._s.smtp_username and password:
                    server.login(self._s.smtp_username, password)
                server.send_message(message)
        except smtplib.SMTPAuthenticationError:
            raise ExternalServiceError("SMTP recusou login",
                                       public_message="O servidor de e-mail recusou o login "
                                       "(confira usuário e senha de app).") from None
        except (smtplib.SMTPException, OSError, ssl.SSLError) as exc:
            raise ExternalServiceError(f"SMTP falhou: {type(exc).__name__}",
                                       public_message="Não consegui enviar o e-mail.") from None

    async def _post_json(self, url: str, payload: dict[str, Any], what: str) -> None:
        try:
            async with httpx.AsyncClient(timeout=SEND_TIMEOUT_SECONDS, transport=self._transport,
                                         follow_redirects=False) as client:
                response = await client.post(url, json=payload)
        except httpx.HTTPError as exc:
            raise ExternalServiceError(f"{what}: {type(exc).__name__}",
                                       public_message=f"Não consegui enviar pelo {what}.") \
                from None
        if response.status_code >= 300:
            raise ExternalServiceError(f"{what}: HTTP {response.status_code}",
                                       public_message=f"O {what} recusou a mensagem "
                                       f"(HTTP {response.status_code}).")

    async def _send_telegram(self, name: str, text: str) -> None:
        token = self._s.telegram_bot_token.get_secret_value() if self._s.telegram_bot_token \
            else ""
        await self._post_json(
            f"https://api.telegram.org/bot{token}/sendMessage",
            {"chat_id": self._s.telegram_contacts[name], "text": text,
             "disable_web_page_preview": True},
            "Telegram")

    async def _send_discord(self, name: str, text: str) -> None:
        url = self._s.discord_webhooks[name].get_secret_value()
        await self._post_json(url, {"content": text, "allowed_mentions": {"parse": []}},
                              "Discord")
