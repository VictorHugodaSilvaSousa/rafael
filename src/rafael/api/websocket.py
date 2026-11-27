"""``/ws``: eventos em tempo real para o dashboard.

- Autenticação pelo cookie de sessão (nunca token na URL).
- ``Origin`` precisa estar na allowlist, contra cross-site WebSocket hijacking.
- Limite de conexões por usuário.
- Heartbeat periódico que **revalida a sessão**: logout/revogação/expiração derrubam a conexão.
- Backpressure: se a fila do assinante encher, a conexão fecha (1013) em vez de acumular.
- Desconexão detectada por uma task receptora; as duas tasks são canceladas juntas.
"""

from __future__ import annotations

import asyncio
import contextlib

from fastapi import APIRouter, WebSocket
from starlette.websockets import WebSocketDisconnect

from rafael.api.auth import SESSION_COOKIE
from rafael.bootstrap import AppContext
from rafael.core.errors import AuthenticationError
from rafael.core.events import Subscription
from rafael.core.logging import get_logger

log = get_logger(__name__)

router = APIRouter()

MAX_CONNECTIONS_PER_USER = 5
CLOSE_POLICY = 1008
CLOSE_TRY_AGAIN = 1013
CLOSE_UNAUTHENTICATED = 4401


@router.websocket("/ws")
async def events_ws(ws: WebSocket) -> None:
    ctx: AppContext = ws.app.state.ctx
    # Origem estrangeira: recusa o handshake (HTTP 403), sem nunca aceitar.
    if ws.headers.get("origin") not in ctx.settings.allowed_origins:
        await ws.close(code=CLOSE_POLICY)
        return
    token = ws.cookies.get(SESSION_COOKIE)
    try:
        principal = await ctx.sessions.authenticate(token)
    except AuthenticationError:
        # Mesma origem, sem sessão: aceita só para fechar com um código que o dashboard
        # entende (4401 → mostrar login). Nenhum evento é enviado.
        await ws.accept()
        await ws.close(code=CLOSE_UNAUTHENTICATED)
        return
    await ws.accept()
    if ctx.events.subscriber_count(principal.user_id) >= MAX_CONNECTIONS_PER_USER:
        await ws.close(code=CLOSE_TRY_AGAIN)
        return

    subscription = ctx.events.subscribe(principal.user_id)
    heartbeat: float = ws.app.state.ws_heartbeat_seconds
    # Concorrência estruturada: a primeira tarefa que terminar cancela a outra, e se o
    # próprio handler for cancelado (desligamento do servidor), o TaskGroup cancela e
    # AGUARDA as duas. Não sobram tarefas órfãs lendo streams já fechados.
    try:
        async with asyncio.TaskGroup() as group:
            sender = group.create_task(_send_loop(ws, subscription, ctx, token, heartbeat))
            receiver = group.create_task(_receive_loop(ws))
            sender.add_done_callback(lambda _: receiver.cancel())
            receiver.add_done_callback(lambda _: sender.cancel())
    except* WebSocketDisconnect:
        pass  # cliente saiu: fim normal
    except* Exception as group_error:
        for exc in group_error.exceptions:
            log.error("websocket_task_failed", error_type=type(exc).__name__, exc_info=exc)
    finally:
        subscription.close()


async def _send_loop(ws: WebSocket, sub: Subscription, ctx: AppContext, token: str | None,
                     heartbeat: float) -> None:
    while True:
        try:
            event = await asyncio.wait_for(sub.get(), timeout=heartbeat)
        except TimeoutError:
            if sub.overflowed:
                await _close(ws, CLOSE_TRY_AGAIN)
                return
            try:
                await ctx.sessions.authenticate(token)
            except AuthenticationError:
                await _close(ws, CLOSE_UNAUTHENTICATED)
                return
            if not await _send(ws, {"type": "ping"}):
                return
            continue
        if not await _send(ws, event.to_json()):
            return


async def _send(ws: WebSocket, payload: dict[str, object]) -> bool:
    """Envia; devolve False se o cliente já desconectou (corrida normal com o fechamento)."""
    try:
        await ws.send_json(payload)
    except (WebSocketDisconnect, RuntimeError, OSError):
        return False
    return True


async def _receive_loop(ws: WebSocket) -> None:
    while True:
        message = await ws.receive()
        if message["type"] == "websocket.disconnect":
            return


async def _close(ws: WebSocket, code: int) -> None:
    with contextlib.suppress(RuntimeError, WebSocketDisconnect):
        await ws.close(code=code)
