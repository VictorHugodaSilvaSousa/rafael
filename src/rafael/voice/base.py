"""Contratos de voz (requisito 10) e limites de áudio.

Formato de entrada único: PCM 16 bits, mono, 16 kHz, little-endian. Quem captura é o
navegador (com permissão e indicador visual do próprio navegador); o servidor só recebe.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Protocol

from rafael.core.errors import ExternalServiceError, InputValidationError

SAMPLE_RATE = 16_000
BYTES_PER_SAMPLE = 2
MAX_UTTERANCE_SECONDS = 30
MAX_UTTERANCE_BYTES = SAMPLE_RATE * BYTES_PER_SAMPLE * MAX_UTTERANCE_SECONDS
MIN_UTTERANCE_BYTES = SAMPLE_RATE * BYTES_PER_SAMPLE // 4  # 250 ms


class VoiceUnavailableError(ExternalServiceError):
    code = "voice_unavailable"
    default_public_message = "A voz não está disponível."


class SpeechToText(Protocol):
    name: str

    async def transcribe(self, audio: bytes, sample_rate: int) -> str: ...


class TextToSpeech(Protocol):
    name: str

    def synthesize(self, text: str) -> AsyncIterator[bytes]: ...


def validate_pcm16(audio: bytes, sample_rate: int) -> float:
    """Valida o áudio e devolve a duração em segundos."""
    if sample_rate != SAMPLE_RATE:
        raise InputValidationError(f"taxa {sample_rate} Hz",
                                   public_message="Áudio precisa ser 16 kHz.")
    if len(audio) % BYTES_PER_SAMPLE:
        raise InputValidationError("PCM com tamanho ímpar",
                                   public_message="Áudio corrompido.")
    if len(audio) > MAX_UTTERANCE_BYTES:
        raise InputValidationError(
            "fala longa demais",
            public_message=f"Fale no máximo {MAX_UTTERANCE_SECONDS} segundos por vez.")
    if len(audio) < MIN_UTTERANCE_BYTES:
        raise InputValidationError("fala curta demais",
                                   public_message="Não ouvi nada. Segure o botão e fale.")
    return len(audio) / (SAMPLE_RATE * BYTES_PER_SAMPLE)
