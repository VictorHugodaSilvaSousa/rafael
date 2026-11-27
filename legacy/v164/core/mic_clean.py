"""Análise do microfone: separa fala de ruído para a interrupção por voz (o PCM enviado ao Gemini não é alterado).

* remove o nível DC (zumbido de linha) que confunde o detector de voz;
* porta de ruído adaptativa: aprende o ruído de fundo e abaixa o que está só no nível dele
  (chiado, ventilador, respiração), sem cortar a fala (a porta fecha com atraso e abre na hora);
* diz se o bloco é fala, para a interrupção por voz exigir fala de verdade e não ruído.
Puro numpy, sem rede, sem gravar nada.
"""
from __future__ import annotations

import numpy as np

LISTENING_RULES = (
    "LISTENING: the audio can be noisy (headset, fan, other people, videos). Only act on words you clearly "
    "heard. If a request is unclear, cut off, silent or you are not sure what was said, ask the user to "
    "repeat in one short sentence. Never invent, complete or guess what the user said, never answer a "
    "question nobody asked, and do not react to background noise, music or video audio as if it were the user."
)


class MicCleaner:
    def __init__(self, ratio: float = 2.6, min_speech_rms: int = 260, hangover_blocks: int = 10,
                 closed_gain: float = 0.08):
        self.ratio = ratio
        self.min_speech_rms = min_speech_rms
        self.hangover_blocks = hangover_blocks
        self.closed_gain = closed_gain
        self.floor = 120.0
        self._dc = 0.0
        self._open_for = 0

    def process(self, pcm: bytes) -> tuple[bytes, bool]:
        """(PCM16 limpo, é_fala). Blocos vazios ou ímpares voltam como vieram."""
        if len(pcm) < 2 or len(pcm) % 2:
            return pcm, False
        x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
        self._dc = 0.98 * self._dc + 0.02 * float(x.mean())
        x -= self._dc
        rms = float(np.sqrt(np.mean(x * x)))
        if rms < self.floor * 1.6 or rms < self.min_speech_rms * 0.5:
            self.floor = float(min(1500.0, max(40.0, 0.97 * self.floor + 0.03 * rms)))
        speech = rms >= max(self.floor * self.ratio, self.min_speech_rms)
        gate_open = speech or self._open_for > 0
        if speech:
            self._open_for = self.hangover_blocks
        elif self._open_for > 0:
            self._open_for -= 1
        if not gate_open:
            x *= self.closed_gain
        return np.clip(x, -32768, 32767).astype("<i2").tobytes(), speech
