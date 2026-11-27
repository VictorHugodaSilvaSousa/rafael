"""Fala → texto local com ``faster-whisper`` (o mesmo motor do v164).

- Import preguiçoso: sem o extra ``rafael[voice]``, a voz fica indisponível com uma mensagem
  clara, e o resto do Rafael funciona.
- O modelo é carregado uma vez (numa thread, com lock); na primeira vez ele é baixado do
  Hugging Face e fica em cache local. Depois, a transcrição é 100% offline.
- ``initial_prompt`` com o nome "Rafael" ajuda o modelo a não transcrever "Grafael".
"""

from __future__ import annotations

import asyncio
import importlib.util
import threading
from typing import Any

from rafael.core.logging import get_logger
from rafael.voice.base import VoiceUnavailableError, validate_pcm16

log = get_logger(__name__)

INITIAL_PROMPT = "Rafael, assistente pessoal. Conversa em português do Brasil."


class WhisperSTT:
    def __init__(self, *, model_size: str, language: str, cpu_threads: int) -> None:
        self.name = f"faster-whisper:{model_size}"
        self._model_size = model_size
        self._language = language
        self._threads = cpu_threads
        self._model: Any = None
        self._lock = threading.Lock()

    @staticmethod
    def installed() -> bool:
        # Só procura o pacote: importar faster_whisper (ctranslate2/onnxruntime) leva segundos.
        return importlib.util.find_spec("faster_whisper") is not None

    def _load(self) -> Any:
        with self._lock:
            if self._model is None:
                try:
                    from faster_whisper import WhisperModel
                except ImportError:
                    raise VoiceUnavailableError(
                        "faster-whisper ausente",
                        public_message="Reconhecimento de fala não instalado: "
                        "pip install \"rafael[voice]\".") from None
                log.info("stt_model_loading", model=self._model_size)
                self._model = WhisperModel(self._model_size, device="cpu",
                                           compute_type="int8", cpu_threads=self._threads)
                log.info("stt_model_ready", model=self._model_size)
            return self._model

    async def warmup(self) -> None:
        await asyncio.to_thread(self._load)

    async def transcribe(self, audio: bytes, sample_rate: int) -> str:
        validate_pcm16(audio, sample_rate)
        return await asyncio.to_thread(self._transcribe, audio)

    def _transcribe(self, audio: bytes) -> str:
        import numpy as np

        model = self._load()
        samples = np.frombuffer(audio, dtype="<i2").astype(np.float32) / 32768.0
        segments, _ = model.transcribe(samples, language=self._language, beam_size=1,
                                       vad_filter=True, initial_prompt=INITIAL_PROMPT)
        return " ".join(segment.text.strip() for segment in segments).strip()
