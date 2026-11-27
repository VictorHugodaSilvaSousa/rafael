"""Contrato de provider de LLM.

O provider só **sugere**: devolve texto e/ou pedidos de ferramenta. Ele nunca executa nada.
Tudo que retorna é tratado como não confiável pelo ``ChatService`` e pelo executor.
"""

from __future__ import annotations

from typing import Any, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field

from rafael.tools.schemas import ToolSpec

Role = Literal["system", "user", "assistant", "tool"]


class ToolCallRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: str = Field(max_length=128)
    name: str = Field(max_length=64)
    arguments: dict[str, Any]


class ChatMessage(BaseModel):
    model_config = ConfigDict(frozen=True)

    role: Role
    content: str
    tool_call_id: str | None = None
    name: str | None = None
    tool_calls: tuple[ToolCallRequest, ...] = ()


class LLMResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str = ""
    tool_calls: tuple[ToolCallRequest, ...] = ()


class LLMProvider(Protocol):
    name: str

    async def complete(
        self, messages: list[ChatMessage], tools: list[ToolSpec]
    ) -> LLMResponse: ...
