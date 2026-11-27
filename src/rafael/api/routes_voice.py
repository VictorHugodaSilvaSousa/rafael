"""Estado e preferências da voz (qual voz responde: a do navegador ou um perfil clonado)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from rafael.api.auth import CsrfPrincipal, Ctx, Principal
from rafael.core.errors import InputValidationError
from rafael.voice.profiles import VoiceSettings
from rafael.voice.service import VoiceService

router = APIRouter(prefix="/api/voice", tags=["voice"])


def _voice(ctx: Ctx) -> VoiceService:
    if ctx.voice is None:
        raise InputValidationError("voz desligada",
                                   public_message="A voz está desligada (RAFAEL_VOICE_ENABLED).")
    return ctx.voice


@router.get("")
async def voice_status(ctx: Ctx, principal: Principal) -> dict[str, Any]:
    if ctx.voice is None:
        return {"enabled": False}
    return {"enabled": True, **await ctx.voice.status(principal.user_id)}


@router.put("/settings")
async def put_settings(body: VoiceSettings, ctx: Ctx, principal: CsrfPrincipal) -> VoiceSettings:
    voice = _voice(ctx)
    if body.tts_engine == "voicestudio" and voice.voicestudio is None:
        raise InputValidationError("voicestudio indisponível",
                                   public_message="VoiceStudio não configurado.")
    return await voice.profiles.update_settings(principal.user_id, body)
