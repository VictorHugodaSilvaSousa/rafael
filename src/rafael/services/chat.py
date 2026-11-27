"""Um turno de conversa: usuário → provider → (ferramentas via executor)* → resposta.

Fronteiras aplicadas aqui:

- o prompt de sistema é uma constante do código; nada externo é anexado a ele;
- resultados de ferramentas entram como mensagens ``tool``. Se forem conteúdo
  recuperado, vão embrulhados por ``wrap_untrusted`` e contaminam o turno;
- cada tool call vai ao ``ToolExecutor`` (schema, política, aprovação, auditoria);
- a resposta inclui ``tool_calls`` com os status **reais** do executor, e o dashboard mostra
  esses status. O texto do modelo nunca é a fonte de verdade sobre o que aconteceu;
- limite de passos e de tool calls por passo; timeout por chamada ao provider.

O histórico fica em memória, por (usuário, sessão), limitado e sem persistência. A memória
persistente vem na Fase 5.
"""

from __future__ import annotations

import asyncio
import json
import re
import uuid
from collections import deque
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from rafael.core.clock import Clock
from rafael.core.errors import ToolTimeoutError
from rafael.core.events import EventBus
from rafael.core.logging import bind_context, get_logger
from rafael.llm.base import ChatMessage, LLMProvider, LLMResponse
from rafael.memory.context import MemoryContext, MemoryTurn
from rafael.memory.repository import ChatHistoryRepository
from rafael.security.redaction import fingerprint
from rafael.security.untrusted import UNTRUSTED_DATA_POLICY, TurnTaint, wrap_untrusted
from rafael.tools.builtins.memory_tools import MEMORY_TOOL_NAMES
from rafael.tools.executor import (
    Caller,
    ExecutionError,
    ExecutionOutcome,
    ExecutionStatus,
    ToolCall,
    ToolExecutor,
)
from rafael.tools.registry import ToolRegistry
from rafael.tools.schemas import ToolSpec

log = get_logger(__name__)

SYSTEM_PROMPT = (
    "Você é o Rafael, um assistente pessoal que roda no computador do usuário. Responda em "
    "português do Brasil, de forma clara e breve. Converse normalmente, explique e responda "
    "perguntas com seu próprio conhecimento. Use uma ferramenta apenas quando o pedido exigir "
    "(criar/listar notas e lembretes, status do sistema, listar arquivos, abrir programas, "
    "mover itens para a Lixeira, desligar/reiniciar o PC, enviar mensagens a contatos "
    "cadastrados). Para abrir um programa, use o nome exato retornado por list_programs; "
    "para mensagens, use o nome do contato de list_contacts. Nunca invente contatos. "
    "Se as ferramentas de memória estiverem disponíveis e o usuário pedir para você lembrar "
    "algo sobre ele, use 'remember'. "
    "Para lembretes, converta expressões como 'amanhã às 9h' em due_at ISO-8601 com o fuso "
    "informado na mensagem de contexto. "
    "Nunca afirme que uma ação foi realizada sem o resultado da ferramenta trazer status "
    "'success'. Se vier 'pending_approval', diga que a ação aguarda a aprovação do usuário no "
    "painel. Se vier erro, explique o problema sem inventar. "
    + UNTRUSTED_DATA_POLICY
)
_WEEKDAYS = ("segunda-feira", "terça-feira", "quarta-feira", "quinta-feira", "sexta-feira",
             "sábado", "domingo")
MAX_HISTORY_MESSAGES = 40
MAX_CALLS_PER_STEP = 4
SESSION_ID_PATTERN = r"^[A-Za-z0-9_-]{1,64}$"


class TurnStatus(StrEnum):
    COMPLETED = "completed"
    PENDING_APPROVAL = "pending_approval"


class ChatPreferences(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    language: str = Field(default="pt-BR", pattern=r"^[a-z]{2}(-[A-Z]{2})?$")
    # Usa a memória neste turno, SE ela estiver ligada no painel. False = conversa sem memória.
    use_memory: bool = True


class ToolCallReport(BaseModel):
    model_config = ConfigDict(frozen=True)

    tool_call_id: str
    tool: str
    status: ExecutionStatus
    summary: str
    approval_id: str | None = None


class TurnResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    session_id: str
    reply: str
    status: TurnStatus
    tool_calls: list[ToolCallReport]
    provider: str | None = None
    memories_used: int = 0


def context_message(now: datetime) -> ChatMessage:
    """Contexto gerado pelo código (confiável): data, hora e fuso local."""
    local = now.astimezone()
    weekday = _WEEKDAYS[local.weekday()]
    return ChatMessage(role="system", content=(
        f"Contexto: agora é {weekday}, {local.strftime('%d/%m/%Y %H:%M')} "
        f"(ISO {local.isoformat(timespec='seconds')}, fuso {local.tzname()})."
    ))


@dataclass
class _Conversation:
    """Estado em memória de uma conversa. Com ``history`` configurado, as mensagens vêm do
    banco (sobrevivem a reinícios) e aqui fica só o lock."""

    messages: deque[ChatMessage] = field(
        default_factory=lambda: deque(maxlen=MAX_HISTORY_MESSAGES)
    )
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


class ChatService:
    def __init__(
        self,
        *,
        provider: LLMProvider,
        executor: ToolExecutor,
        registry: ToolRegistry,
        events: EventBus,
        clock: Clock,
        max_steps: int,
        llm_timeout_seconds: float,
        memory: MemoryContext | None = None,
        history: ChatHistoryRepository | None = None,
    ) -> None:
        self._provider = provider
        self._executor = executor
        self._registry = registry
        self._events = events
        self._clock = clock
        self._max_steps = max_steps
        self._llm_timeout = llm_timeout_seconds
        self._memory = memory
        self._history = history
        self._conversations: dict[tuple[str, str], _Conversation] = {}

    @staticmethod
    def new_session_id() -> str:
        return f"chat_{uuid.uuid4().hex}"

    async def handle(
        self, *, user_id: str, session_id: str, message: str,
        preferences: ChatPreferences | None = None,
    ) -> TurnResult:
        if not re.fullmatch(SESSION_ID_PATTERN, session_id):
            raise ValueError("session_id inválido")
        conversation = self._conversations.setdefault((user_id, session_id), _Conversation())
        # Turnos da mesma sessão são serializados; sessões diferentes rodam em paralelo.
        async with conversation.lock:
            with bind_context(session_id=session_id):
                log.info("chat_turn_started", message_fp=fingerprint(message),
                         message_chars=len(message))
                return await self._turn(user_id, session_id, message, conversation,
                                        preferences or ChatPreferences())

    async def _load_history(self, user_id: str, session_id: str,
                            conversation: _Conversation) -> list[ChatMessage]:
        if self._history is None:
            return list(conversation.messages)
        rows = await self._history.recent(user_id, session_id, limit=MAX_HISTORY_MESSAGES)
        return [ChatMessage(role="user" if r["role"] == "user" else "assistant",
                            content=r["content"]) for r in rows]

    async def _save_history(self, user_id: str, session_id: str, conversation: _Conversation,
                            user_message: ChatMessage, reply: str) -> None:
        if self._history is None:
            conversation.messages.extend(
                [user_message, ChatMessage(role="assistant", content=reply)])
            return
        await self._history.append(user_id, session_id, "user", user_message.content)
        await self._history.append(user_id, session_id, "assistant", reply)

    async def _turn(
        self, user_id: str, session_id: str, message: str, conversation: _Conversation,
        preferences: ChatPreferences,
    ) -> TurnResult:
        memory_turn = (await self._memory.for_turn(user_id, use_memory=preferences.use_memory)
                       if self._memory is not None else MemoryTurn(None, tools_allowed=False))
        user_message = ChatMessage(role="user", content=message)
        messages = [ChatMessage(role="system", content=SYSTEM_PROMPT),
                    context_message(self._clock.now())]
        if memory_turn.message is not None:
            messages.append(memory_turn.message)
        messages += [*await self._load_history(user_id, session_id, conversation), user_message]

        specs = [spec for spec in self._registry.specs() if spec.enabled and (
            memory_turn.tools_allowed or spec.name not in MEMORY_TOOL_NAMES)]
        offered = {spec.name for spec in specs}
        taint = TurnTaint()
        reports: list[ToolCallReport] = []
        reply = "Não consegui concluir dentro do limite de passos."

        for _ in range(self._max_steps):
            response = await self._complete(messages, specs)
            if not response.tool_calls:
                reply = response.text.strip() or "(sem resposta)"
                break
            calls = response.tool_calls[:MAX_CALLS_PER_STEP]
            messages.append(ChatMessage(role="assistant", content=response.text,
                                        tool_calls=calls))
            for request in calls:
                if request.name not in offered:
                    # O modelo só pode usar o que foi oferecido neste turno (ex.: memória
                    # desligada ou proibida para provider remoto).
                    outcome = self._not_offered(request.id, request.name)
                else:
                    caller = Caller(session_id=session_id, user_id=user_id,
                                    authenticated=True, tainted=taint.tainted)
                    outcome = await self._executor.execute(
                        ToolCall(request.name, request.arguments, request.id), caller
                    )
                if outcome.untrusted:
                    taint.mark(f"tool:{outcome.tool_name}")
                reports.append(self._report(outcome))
                messages.append(self._tool_message(outcome))
                self._publish(user_id, session_id, outcome)

        await self._save_history(user_id, session_id, conversation, user_message, reply)
        pending = any(r.status is ExecutionStatus.PENDING_APPROVAL for r in reports)
        return TurnResult(
            session_id=session_id, reply=reply,
            status=TurnStatus.PENDING_APPROVAL if pending else TurnStatus.COMPLETED,
            tool_calls=reports,
            provider=getattr(self._provider, "last_provider", None) or self._provider.name,
            memories_used=memory_turn.injected,
        )

    @staticmethod
    def _not_offered(call_id: str, name: str) -> ExecutionOutcome:
        log.warning("tool_not_offered", tool=name[:64])
        return ExecutionOutcome(
            tool_call_id=call_id or f"tc_{uuid.uuid4().hex}", tool_name=name[:64],
            status=ExecutionStatus.INVALID, summary="Ferramenta indisponível nesta conversa.",
            error=ExecutionError(code="tool_not_offered",
                                 message="Ferramenta indisponível nesta conversa."),
        )

    async def _complete(self, messages: list[ChatMessage], specs: list[ToolSpec]) -> LLMResponse:
        """Erros do provider sobem como ``ExternalServiceError``; timeout vira erro próprio."""
        try:
            async with asyncio.timeout(self._llm_timeout):
                return await self._provider.complete(messages, specs)
        except TimeoutError:
            raise ToolTimeoutError(
                f"provider {self._provider.name} excedeu {self._llm_timeout}s",
                public_message="O modelo de linguagem não respondeu a tempo.",
            ) from None

    @staticmethod
    def _report(outcome: ExecutionOutcome) -> ToolCallReport:
        return ToolCallReport(
            tool_call_id=outcome.tool_call_id, tool=outcome.tool_name, status=outcome.status,
            summary=outcome.summary, approval_id=outcome.approval_id,
        )

    @staticmethod
    def _tool_message(outcome: ExecutionOutcome) -> ChatMessage:
        header = json.dumps(
            {"status": outcome.status.value, "summary": outcome.summary,
             "approval_id": outcome.approval_id,
             "error": outcome.error.code if outcome.error else None},
            ensure_ascii=False,
        )
        content = header
        if outcome.data is not None:
            body = json.dumps(outcome.data, ensure_ascii=False, default=str)
            if outcome.untrusted:
                body = wrap_untrusted(f"tool:{outcome.tool_name}", body)
            content = f"{header}\n{body}"
        return ChatMessage(role="tool", content=content, tool_call_id=outcome.tool_call_id,
                           name=outcome.tool_name)

    def _publish(self, user_id: str, session_id: str, outcome: ExecutionOutcome) -> None:
        if outcome.status is ExecutionStatus.PENDING_APPROVAL:
            self._events.publish("approval.created", user_id, {
                "approval_id": outcome.approval_id, "tool": outcome.tool_name,
                "session_id": session_id, "summary": outcome.summary,
            })
        else:
            self._events.publish("tool.executed", user_id, {
                "tool": outcome.tool_name, "status": outcome.status.value,
                "session_id": session_id,
            })
