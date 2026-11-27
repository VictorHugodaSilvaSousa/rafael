"""``/ws/voice``: conversa por voz (apertar para falar).

Protocolo (cliente → servidor):
- texto ``{"type":"start"}``: começa uma fala; quadros **binários** = PCM16 mono 16 kHz;
- texto ``{"type":"stop","session_id":"chat_..."}``: fim da fala → processa o turno;
- texto ``{"type":"cancel"}``: interrompe gravação/turno (inclusive a fala da resposta).

Servidor → cliente: ``ready``, ``listening``, ``transcript``, ``reply``, ``speak`` (o
navegador fala com a voz do sistema) ou ``audio_start`` + binário WAV + ``audio_end``,
``done``, ``busy``, ``cancelled``, ``error``.

Segurança: mesma autenticação do ``/ws`` (cookie de sessão + Origin na allowlist), sessão
revalidada a cada turno, limite de turnos por minuto, quadros de no máximo 64 KiB e o turno
cancelado e aguardado quando a conexão cai (sem tarefa órfã).
"""

from __future__ import annotations

import contextlib
import json
import re
from typing import Any

from fastapi import APIRouter, WebSocket
from starlette.websockets import WebSocketDisconnect

from rafael.api.auth import SESSION_COOKIE
from rafael.bootstrap import AppContext
from rafael.core.errors import AuthenticationError, RateLimitedError
from rafael.core.logging import bind_context, get_logger
from rafael.security.ratelimit import RateLimiter
from rafael.services.chat import SESSION_ID_PATTERN, ChatService
from rafael.voice.service import VoiceSession

log = get_logger(__name__)
router = APIRouter()

MAX_FRAME_BYTES = 64 * 1024
CLOSE_POLICY = 1008
CLOSE_UNAUTHENTICATED = 4401
CLOSE_UNAVAILABLE = 4503
TURNS_PER_MINUTE = 20


@router.websocket("/ws/voice")
async def voice_ws(ws: WebSocket) -> None:
    ctx: AppContext = ws.app.state.ctx
    if ws.headers.get("origin") not in ctx.settings.allowed_origins:
        await ws.close(code=CLOSE_POLICY)
        return
    token = ws.cookies.get(SESSION_COOKIE)
    try:
        principal = await ctx.sessions.authenticate(token)
    except AuthenticationError:
        await ws.accept()
        await ws.close(code=CLOSE_UNAUTHENTICATED)
        return
    await ws.accept()
    if ctx.voice is None:
        await ws.close(code=CLOSE_UNAVAILABLE, reason="voz desligada")
        return

    limiter: RateLimiter = ws.app.state.voice_limiter

    async def send(message: dict[str, Any] | bytes) -> None:
        if isinstance(message, bytes):
            await ws.send_bytes(message)
        else:
            await ws.send_json(message)

    session = VoiceSession(ctx.voice, user_id=principal.user_id, send=send)
    tts = await ctx.voice.tts_for(principal.user_id)
    await send({"type": "ready", "tts": "browser" if tts is None else tts.name})
    with bind_context(session_id=principal.session_id):
        try:
            while True:
                message = await ws.receive()
                if message["type"] == "websocket.disconnect":
                    break
                data = message.get("bytes")
                if data is not None:
                    if len(data) > MAX_FRAME_BYTES:
                        await send({"type": "error", "code": "frame_too_large",
                                    "message": "Quadro de áudio grande demais."})
                        continue
                    session.feed(data)
                    continue
                await _handle_control(ws, ctx, token, limiter, session, principal.user_id,
                                      message.get("text") or "")
        except (WebSocketDisconnect, RuntimeError):
            pass
        finally:
            await session.close()


async def _handle_control(ws: WebSocket, ctx: AppContext, token: str | None,
                          limiter: RateLimiter, session: VoiceSession, user_id: str,
                          raw: str) -> None:
    try:
        command = json.loads(raw)
    except json.JSONDecodeError:
        command = {}
    kind = command.get("type") if isinstance(command, dict) else None
    if kind == "start":
        try:
            await ctx.sessions.authenticate(token)  # revalida a cada fala
        except AuthenticationError:
            with contextlib.suppress(RuntimeError, WebSocketDisconnect):
                await ws.close(code=CLOSE_UNAUTHENTICATED)
            raise WebSocketDisconnect(CLOSE_UNAUTHENTICATED) from None
        try:
            limiter.check(f"voice:{user_id}")
        except RateLimitedError as exc:
            await ws.send_json({"type": "error", "code": exc.code,
                                "message": exc.public_message})
            return
        await session.start()
    elif kind == "stop":
        requested = command.get("session_id")
        chat_session = (requested if isinstance(requested, str)
                        and re.fullmatch(SESSION_ID_PATTERN, requested)
                        else ChatService.new_session_id())
        await session.stop(chat_session)
    elif kind == "cancel":
        await session.cancel()
    else:
        await ws.send_json({"type": "error", "code": "bad_message",
                            "message": "Mensagem desconhecida."})
