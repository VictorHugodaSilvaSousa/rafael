"""Mensagens: ``list_contacts`` e ``send_message`` (e-mail, Telegram, Discord).

O modelo escolhe o contato pelo **nome cadastrado**; a prévia de aprovação mostra o canal,
o destinatário real e o texto completo. Sem aprovação, nada é enviado.
"""

from __future__ import annotations

from typing import Literal

from pydantic import Field, field_validator

from rafael.core.errors import InputValidationError
from rafael.messaging.gateway import CHANNEL_LABELS, MAX_TEXT_CHARS, MessageGateway
from rafael.tools.registry import (
    PrepareContext,
    ToolContext,
    ToolInput,
    ToolResult,
    ToolServices,
    define_tool,
)


def _gateway(services: ToolServices) -> MessageGateway:
    if services.messaging is None:
        raise InputValidationError("mensagens desligadas",
                                   public_message="Envio de mensagens está desligado.")
    return services.messaging


class ListContactsInput(ToolInput):
    pass


class SendMessageInput(ToolInput):
    channel: Literal["email", "telegram", "discord"]
    to: str = Field(pattern=r"^[a-z][a-z0-9_]{0,31}$",
                    description="Nome do contato cadastrado (ver list_contacts)")
    text: str = Field(min_length=1, max_length=MAX_TEXT_CHARS)
    subject: str | None = Field(default=None, max_length=150,
                                description="Assunto (só para e-mail)")

    @field_validator("subject")
    @classmethod
    def _single_line(cls, value: str | None) -> str | None:
        if value is not None and any(ch in value for ch in "\r\n"):
            raise ValueError("o assunto não pode ter quebra de linha")
        return value


@define_tool(
    name="list_contacts",
    description="Lista os contatos cadastrados por canal (e-mail, Telegram, Discord).",
    input_model=ListContactsInput,
    effect_class="read_only",
    permissions={"messages:read"},
    data_access=("contacts",),
    timeout_seconds=5,
    max_concurrency=4,
)
async def list_contacts(args: ListContactsInput, ctx: ToolContext) -> ToolResult:
    channels = _gateway(ctx.services).channels()
    return ToolResult(data={"channels": channels},
                      summary=f"Canais configurados: {', '.join(channels) or 'nenhum'}.")


async def _prepare_send(args: SendMessageInput, ctx: PrepareContext) -> str:
    recipient = _gateway(ctx.services).resolve(args.channel, args.to)
    subject = f"\nAssunto: {args.subject}" if args.channel == "email" and args.subject else ""
    return (f"Enviar por {CHANNEL_LABELS[args.channel]} para {recipient.display}{subject}\n"
            f"---\n{args.text}")


@define_tool(
    name="send_message",
    description="Envia uma mensagem a um contato cadastrado por e-mail, Telegram ou Discord.",
    input_model=SendMessageInput,
    effect_class="external_side_effect",
    requires_approval=True,
    permissions={"messages:send"},
    data_access=("contacts",),
    timeout_seconds=30,
    max_concurrency=1,
    prepare=_prepare_send,
)
async def send_message(args: SendMessageInput, ctx: ToolContext) -> ToolResult:
    gateway = _gateway(ctx.services)
    recipient = gateway.resolve(args.channel, args.to)
    await gateway.send(ctx.user_id, recipient, args.text, subject=args.subject)
    return ToolResult(
        data={"channel": args.channel, "to": args.to},
        summary=f"Mensagem enviada por {CHANNEL_LABELS[args.channel]} para {args.to}.",
        audit_details={"channel": args.channel, "contact": args.to, "chars": len(args.text)},
    )
