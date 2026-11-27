"""Router de providers com fallback explícito.

Tenta os providers em ordem. Se um falhar com erro externo ou timeout, registra o motivo
(sem conteúdo) e passa para o próximo. Se todos falharem, relança o erro do primeiro, que é o
mais informativo para o usuário (ex.: "o Ollama está aberto?").

``last_provider`` diz qual respondeu, e a API devolve isso ao dashboard: o fallback nunca
é silencioso.
"""

from __future__ import annotations

from collections.abc import Sequence

from rafael.core.errors import ExternalServiceError, RafaelError, ToolTimeoutError
from rafael.core.logging import get_logger
from rafael.llm.base import ChatMessage, LLMProvider, LLMResponse
from rafael.tools.schemas import ToolSpec

log = get_logger(__name__)


class LLMRouter:
    def __init__(self, providers: Sequence[LLMProvider]) -> None:
        if not providers:
            raise ValueError("o router precisa de ao menos um provider")
        self._providers = list(providers)
        self.name = "router(" + ", ".join(p.name for p in self._providers) + ")"
        self.last_provider: str | None = None

    @property
    def primary(self) -> LLMProvider:
        return self._providers[0]

    async def complete(self, messages: list[ChatMessage], tools: list[ToolSpec]) -> LLMResponse:
        first_error: RafaelError | None = None
        for index, provider in enumerate(self._providers):
            try:
                response = await provider.complete(messages, tools)
            except (ExternalServiceError, ToolTimeoutError) as exc:
                first_error = first_error or exc
                remaining = len(self._providers) - index - 1
                log.warning("llm_provider_failed", provider=provider.name, error_code=exc.code,
                            fallback_available=remaining > 0)
                continue
            self.last_provider = provider.name
            if index > 0:
                log.warning("llm_fallback_used", provider=provider.name)
            return response
        raise first_error or ExternalServiceError("nenhum provider respondeu")
