"""Provider mock determinístico: funciona sem chave e sem rede.

Interpreta comandos simples em português e devolve tool calls. Depois que as ferramentas
rodam, monta a resposta **a partir dos status reais do executor**. Nunca afirma que uma
ação aconteceu se o executor não confirmou ``success``.

Comandos reconhecidos (sem diferenciar maiúsculas/acentos):
    status | sistema                          → get_system_status
    notas | minhas notas | listar notas       → list_notes
    nota: <título> [| <conteúdo>]             → create_note
    lembretes                                  → list_reminders
    lembrete em <N> minutos|horas: <texto>     → create_reminder
    arquivos <raiz>[/<caminho>]               → list_files
"""

from __future__ import annotations

import json
import re
import unicodedata
import uuid
from datetime import timedelta
from typing import Any

from rafael.core.clock import Clock
from rafael.llm.base import ChatMessage, LLMResponse, ToolCallRequest
from rafael.tools.schemas import ToolSpec

HELP = (
    "Sou o Rafael (modo mock, sem modelo de linguagem). Comandos: 'status', 'notas', "
    "'nota: título | conteúdo', 'lembretes', 'lembrete em 10 minutos: texto', "
    "'arquivos <pasta>', 'programas [nome]', 'abrir <programa>', 'lixeira <pasta>/<arquivo>', "
    "'desligar', 'reiniciar', 'cancelar desligamento', 'contatos', "
    "'telegram <contato>: texto' (ou email/discord)."
)

_STATUS_TEXT = {
    "success": "Feito",
    "pending_approval": "Aguardando sua aprovação",
    "denied": "Não permitido",
    "invalid": "Pedido inválido",
    "error": "Não consegui",
    "timeout": "Demorou demais",
}


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch)).lower().strip()


class MockProvider:
    name = "mock"

    def __init__(self, clock: Clock) -> None:
        self._clock = clock

    async def complete(self, messages: list[ChatMessage], tools: list[ToolSpec]) -> LLMResponse:
        available = {spec.name for spec in tools}
        trailing_tools: list[ChatMessage] = []
        for message in reversed(messages):
            if message.role != "tool":
                break
            trailing_tools.append(message)
        if trailing_tools:
            return LLMResponse(text=self._summarize(list(reversed(trailing_tools))))

        user = next((m for m in reversed(messages) if m.role == "user"), None)
        if user is None:
            return LLMResponse(text=HELP)
        call = self._interpret(user.content)
        if call is None or call.name not in available:
            return LLMResponse(text=HELP)
        return LLMResponse(tool_calls=(call,))

    def _interpret(self, raw: str) -> ToolCallRequest | None:
        text = _fold(raw)

        def call(name: str, arguments: dict[str, Any]) -> ToolCallRequest:
            return ToolCallRequest(id=f"mock_{uuid.uuid4().hex[:12]}", name=name,
                                   arguments=arguments)

        if text in ("status", "sistema", "status do sistema"):
            return call("get_system_status", {})
        if text in ("notas", "minhas notas", "listar notas"):
            return call("list_notes", {})
        if text in ("lembretes", "meus lembretes", "listar lembretes"):
            return call("list_reminders", {})

        note = re.match(r"^nota\s*:\s*(.+)$", raw.strip(), re.IGNORECASE | re.DOTALL)
        if note:
            title, _, body = note.group(1).partition("|")
            return call("create_note", {"title": title.strip()[:200], "body": body.strip()})

        reminder = re.match(r"^lembrete em (\d{1,5}) (minuto|minutos|hora|horas)\s*:\s*(.+)$",
                            text)
        if reminder:
            amount = int(reminder.group(1))
            delta = timedelta(hours=amount) if reminder.group(2).startswith("hora") \
                else timedelta(minutes=amount)
            original_text = raw.split(":", 1)[1].strip()
            due = (self._clock.now() + delta).isoformat()
            return call("create_reminder", {"text": original_text[:500], "due_at": due})

        files = re.match(r"^arquivos\s+([a-z0-9_]+)(?:/(.*))?$", text)
        if files:
            path = raw.strip().split(None, 1)[1].partition("/")[2]
            return call("list_files", {"root": files.group(1), "path": path})

        # Ações sensíveis (sempre viram pedido de aprovação no executor).
        if text in ("desligar", "desligar o pc", "desligar computador"):
            return call("shutdown_computer", {"action": "shutdown"})
        if text in ("reiniciar", "reiniciar o pc", "reiniciar computador"):
            return call("shutdown_computer", {"action": "restart"})
        if text == "cancelar desligamento":
            return call("cancel_shutdown", {})
        if text == "contatos":
            return call("list_contacts", {})
        programs = re.match(r"^programas(?:\s+(.+))?$", text)
        if programs:
            query = raw.strip()[len("programas"):].strip() or None
            return call("list_programs", {"query": query} if query else {})
        if text.startswith("abrir "):
            return call("open_program", {"name": raw.strip()[len("abrir "):].strip()})
        trash = re.match(r"^lixeira\s+([a-z0-9_]+)/(.+)$", text)
        if trash:
            path = raw.strip().split(None, 1)[1].partition("/")[2]
            return call("trash_item", {"root": trash.group(1), "path": path})
        message = re.match(r"^(email|telegram|discord)\s+([a-z0-9_]+)\s*:\s*(.+)$", text,
                           re.DOTALL)
        if message:
            body = raw.split(":", 1)[1].strip()
            return call("send_message", {"channel": message.group(1), "to": message.group(2),
                                         "text": body[:2000]})
        return None

    @staticmethod
    def _summarize(tool_messages: list[ChatMessage]) -> str:
        lines = []
        for message in tool_messages:
            header = message.content.split("\n", 1)[0]
            try:
                outcome = json.loads(header)
            except json.JSONDecodeError:
                lines.append(f"{message.name}: resultado ilegível.")
                continue
            label = _STATUS_TEXT.get(str(outcome.get("status")), "Status desconhecido")
            lines.append(f"{label}: {outcome.get('summary', '')}".strip())
        return "\n".join(lines)
