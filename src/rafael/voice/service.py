"""Orquestração da voz: fala → texto → chat (mesmas regras do texto) → fala.

``VoiceSession`` cuida de uma conexão:
- fila de entrada limitada: no máximo ``MAX_UTTERANCE_BYTES`` (30 s) por fala; excedeu, a fala
  é descartada e o cliente é avisado;
- um turno por vez: áudio novo durante um turno em andamento recebe ``busy`` (backpressure);
- cancelamento: ``cancel()`` interrompe o turno (inclusive a fala sintetizada);
- timeouts separados para transcrição e síntese;
- métricas de latência (``voice stt``, ``voice chat``, ``voice tts``, ``voice total``).

A fala do usuário vira uma mensagem de chat comum: aprovações, memória, auditoria e
contaminação por conteúdo não confiável funcionam exatamente como no texto.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from typing import Any

from rafael.core.errors import InputValidationError, RafaelError, ToolTimeoutError
from rafael.core.logging import get_logger
from rafael.core.metrics import Metrics
from rafael.security.redaction import fingerprint
from rafael.services.chat import ChatService
from rafael.voice.base import (
    MAX_UTTERANCE_BYTES,
    SAMPLE_RATE,
    SpeechToText,
    TextToSpeech,
    VoiceUnavailableError,
    validate_pcm16,
)
from rafael.voice.profiles import VoiceProfileRepository
from rafael.voice.voicestudio import VoiceStudioClient, VoiceStudioTTS

log = get_logger(__name__)

STT_TIMEOUT_SECONDS = 90.0
TTS_TIMEOUT_SECONDS = 120.0
MAX_SPOKEN_CHARS = 800
Send = Callable[[dict[str, Any] | bytes], Awaitable[None]]


def speakable(text: str) -> str:
    """Tira marcação que soa mal em voz alta e limita o tamanho."""
    cleaned = re.sub(r"[*_`#]", "", text)  # só marcação Markdown; mantém < > do texto
    cleaned = re.sub(r"(?m)^\s*>\s?", "", cleaned)  # citações "> " no início da linha
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    if len(cleaned) > MAX_SPOKEN_CHARS:
        cleaned = cleaned[:MAX_SPOKEN_CHARS].rsplit(" ", 1)[0] + "… (resposta completa na tela)"
    return cleaned


class VoiceService:
    def __init__(
        self,
        *,
        stt: SpeechToText | None,
        chat: ChatService,
        profiles: VoiceProfileRepository,
        voicestudio: VoiceStudioClient | None,
        metrics: Metrics,
    ) -> None:
        self.stt = stt
        self._chat = chat
        self.profiles = profiles
        self.voicestudio = voicestudio
        self._metrics = metrics

    @property
    def chat(self) -> ChatService:
        return self._chat

    def observe(self, key: str, started: float) -> None:
        self._metrics.observe(f"voice {key}", (time.perf_counter() - started) * 1000)

    async def warmup(self) -> None:
        warm = getattr(self.stt, "warmup", None)
        if warm is not None:
            await warm()

    async def tts_for(self, user_id: str) -> TextToSpeech | None:
        """``None`` = o navegador fala com a voz do sistema (Windows: Maria, pt-BR)."""
        settings = await self.profiles.get_settings(user_id)
        if settings.tts_engine != "voicestudio" or self.voicestudio is None:
            return None
        profile_id = (await self.profiles.profile_id(settings.profile_name)
                      if settings.profile_name else None)
        return VoiceStudioTTS(self.voicestudio, profile_id)

    async def status(self, user_id: str) -> dict[str, Any]:
        settings = await self.profiles.get_settings(user_id)
        installed = bool(self.stt is not None and getattr(self.stt, "installed", lambda: True)())
        return {
            "stt": {"engine": getattr(self.stt, "name", None), "available": installed},
            "voicestudio": {
                "url": self.voicestudio.base_url if self.voicestudio else None,
                "available": bool(self.voicestudio and await self.voicestudio.available()),
            },
            "settings": settings.model_dump(),
            "profiles": await self.profiles.profiles(),
            "limits": {"max_utterance_seconds": MAX_UTTERANCE_BYTES // (SAMPLE_RATE * 2)},
        }


class VoiceSession:
    def __init__(self, service: VoiceService, *, user_id: str, send: Send) -> None:
        self._service = service
        self._user_id = user_id
        self._send = send
        self._buffer = bytearray()
        self._recording = False
        self._overflow = False
        self._task: asyncio.Task[None] | None = None

    @property
    def busy(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.busy:
            await self._send({"type": "busy", "message": "Ainda estou respondendo."})
            return
        self._buffer.clear()
        self._overflow = False
        self._recording = True
        await self._send({"type": "listening"})

    def feed(self, chunk: bytes) -> None:
        if not self._recording or self._overflow:
            return  # fora de gravação ou já estourou: descarta (fila limitada)
        if len(self._buffer) + len(chunk) > MAX_UTTERANCE_BYTES:
            self._overflow = True
            self._buffer.clear()
            return
        self._buffer.extend(chunk)

    async def stop(self, chat_session_id: str) -> None:
        if not self._recording:
            return
        self._recording = False
        if self._overflow:
            await self._error("too_long", "Fale no máximo 30 segundos por vez.")
            return
        audio = bytes(self._buffer)
        self._buffer.clear()
        self._task = asyncio.create_task(self._turn(audio, chat_session_id),
                                         name="rafael:voice_turn")

    async def cancel(self) -> None:
        self._recording = False
        self._buffer.clear()
        if self.busy and self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            await self._send({"type": "cancelled"})

    async def close(self) -> None:
        """Encerramento da conexão: cancela e aguarda o turno (sem tarefa órfã)."""
        if self._task is not None and not self._task.done():
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)

    async def wait(self) -> None:
        if self._task is not None:
            await asyncio.gather(self._task, return_exceptions=True)

    async def _error(self, code: str, message: str) -> None:
        await self._send({"type": "error", "code": code, "message": message})

    async def _turn(self, audio: bytes, chat_session_id: str) -> None:
        service = self._service
        total = time.perf_counter()
        try:
            validate_pcm16(audio, SAMPLE_RATE)
            if service.stt is None:
                raise VoiceUnavailableError("sem STT")
            started = time.perf_counter()
            try:
                async with asyncio.timeout(STT_TIMEOUT_SECONDS):
                    text = await service.stt.transcribe(audio, SAMPLE_RATE)
            except TimeoutError:
                raise ToolTimeoutError("stt", public_message="Demorei demais para entender "
                                       "o áudio.") from None
            service.observe("stt", started)
            log.info("voice_transcribed", text_fp=fingerprint(text), chars=len(text))
            await self._send({"type": "transcript", "text": text})
            if not text.strip():
                await self._error("empty", "Não entendi. Tente de novo, mais perto do microfone.")
                return

            started = time.perf_counter()
            result = await service.chat.handle(user_id=self._user_id,
                                               session_id=chat_session_id, message=text)
            service.observe("chat", started)
            await self._send({"type": "reply", "session_id": result.session_id,
                              "reply": result.reply, "status": result.status.value,
                              "provider": result.provider,
                              "tool_calls": [c.model_dump(mode="json")
                                             for c in result.tool_calls]})

            spoken = speakable(result.reply)
            tts = await service.tts_for(self._user_id)
            if tts is None:
                await self._send({"type": "speak", "text": spoken})
            else:
                started = time.perf_counter()
                await self._send({"type": "audio_start", "format": "wav"})
                async with asyncio.timeout(TTS_TIMEOUT_SECONDS):
                    async for chunk in tts.synthesize(spoken):
                        await self._send(chunk)  # aguarda o envio: backpressure natural
                await self._send({"type": "audio_end"})
                service.observe("tts", started)
            service.observe("total", total)
            await self._send({"type": "done"})
        except asyncio.CancelledError:
            raise
        except InputValidationError as exc:
            await self._error(exc.code, exc.public_message)
        except TimeoutError:
            await self._error("timeout", "A voz demorou demais para ser gerada.")
        except RafaelError as exc:
            log.warning("voice_turn_failed", error_code=exc.code)
            await self._error(exc.code, exc.public_message)
