"""``POST /api/chat``: um turno de conversa."""

from __future__ import annotations

from typing import Annotated, Any

from fastapi import APIRouter
from fastapi import Path as PathParam
from pydantic import BaseModel, ConfigDict, Field

from rafael.api.auth import CsrfPrincipal, Ctx, Principal
from rafael.core.logging import correlation_id_var
from rafael.services.chat import (
    SESSION_ID_PATTERN,
    ChatPreferences,
    ChatService,
    ToolCallReport,
    TurnStatus,
)

router = APIRouter(prefix="/api", tags=["chat"])

MAX_MESSAGE_CHARS = 4000


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    message: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)
    session_id: str | None = Field(default=None, pattern=SESSION_ID_PATTERN)
    preferences: ChatPreferences = Field(default_factory=ChatPreferences)


class ChatResponse(BaseModel):
    session_id: str
    reply: str
    status: TurnStatus
    tool_calls: list[ToolCallReport]
    provider: str | None
    memories_used: int
    correlation_id: str | None


class DeleteHistory(BaseModel):
    model_config = ConfigDict(extra="forbid")
    confirm: str = Field(pattern=r"^APAGAR$")


@router.get("/chat/sessions")
async def chat_sessions(ctx: Ctx, principal: Principal) -> list[dict[str, Any]]:
    return await ctx.chat_history.sessions(principal.user_id)


@router.get("/chat/sessions/{session_id}")
async def chat_session(
    session_id: Annotated[str, PathParam(pattern=SESSION_ID_PATTERN)], ctx: Ctx,
    principal: Principal,
) -> list[dict[str, str]]:
    return await ctx.chat_history.recent(principal.user_id, session_id, limit=200)


@router.post("/chat/history/delete-all")
async def delete_chat_history(body: DeleteHistory, ctx: Ctx,
                              principal: CsrfPrincipal) -> dict[str, int]:
    return {"deleted": await ctx.chat_history.delete_all(principal.user_id)}


@router.post("/chat")
async def chat(body: ChatRequest, ctx: Ctx, principal: CsrfPrincipal) -> ChatResponse:
    session_id = body.session_id or ChatService.new_session_id()
    result = await ctx.chat.handle(
        user_id=principal.user_id, session_id=session_id, message=body.message,
        preferences=body.preferences,
    )
    return ChatResponse(
        session_id=result.session_id, reply=result.reply, status=result.status,
        tool_calls=result.tool_calls, provider=result.provider,
        memories_used=result.memories_used,
        correlation_id=correlation_id_var.get(),
    )
