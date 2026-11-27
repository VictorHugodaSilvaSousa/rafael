"""Ativação por palavra (wake word) offline com Vosk (github.com/alphacep/vosk-api).

Enquanto o Rafael está "dormindo", o áudio do microfone fica só no PC: o Vosk
procura a palavra de ativação e nada vai para o Gemini. Ao ouvir a palavra, o
áudio desde o início dela é reenviado (o Gemini ouve "Rafael, ..." inteiro) e o
microfone fica aberto por ``awake_seconds`` após a última fala.

Usa o modelo de linguagem completo e só o resultado final da frase: a gramática
restrita e os resultados parciais confundiam palavras parecidas ("Rafaela") com a
palavra de ativação. Nos testes, "Rafael" saiu com confiança ~0,73 e "Rafaela"
com ~0,53, daí o padrão 0,65. O Vosk roda numa thread própria (~6 ms por bloco de 32 ms).
"""
from __future__ import annotations

import collections
import json
import queue
import threading
import time
import unicodedata

_BYTES_PER_SECOND = 16000 * 2  # PCM 16 kHz int16 mono
_SILENCE = bytes(1024)         # 32 ms de silêncio digital


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(ch for ch in text if not unicodedata.combining(ch)).strip()


class WakeWordGate:
    def __init__(self, word: str = "rafael", lang: str = "pt", awake_seconds: float = 25.0,
                 preroll_seconds: float = 12.0, min_conf: float = 0.65, log=print):
        self.word = _fold(word) or "rafael"
        self.lang = lang
        self.awake_seconds = float(awake_seconds)
        self.preroll_seconds = float(preroll_seconds)
        self.min_conf = float(min_conf)
        self._log = log
        self._rec = None
        self._lock = threading.Lock()
        self._preroll: collections.deque = collections.deque()  # (início em s, pcm) na linha do tempo do Vosk
        self._fed_bytes = 0
        self._detected_start: float | None = None
        self._awake_until = 0.0
        self._injected_s = 0.0  # silêncio digital injetado no Vosk (adianta o relógio dele)
        self._noise_floor = 100.0
        self._speech_chunks = 0
        self._quiet_chunks = 0
        # shortcut: se a thread atrasar >32 s, blocos são descartados e o tempo do Vosk
        # adianta em relação ao pre-roll; o efeito é só reenviar um pouco mais de áudio.
        self._queue: queue.Queue = queue.Queue(maxsize=1000)
        threading.Thread(target=self._run, name="wake-word", daemon=True).start()

    # ── thread do Vosk ────────────────────────────────────────────────────
    def _load(self) -> None:
        import vosk

        vosk.SetLogLevel(-1)
        model = vosk.Model(lang=self.lang)  # baixa ~31 MB na primeira vez (~/.cache/vosk)
        rec = vosk.KaldiRecognizer(model, 16000)
        rec.SetWords(True)
        self._rec = rec

    def _run(self) -> None:
        try:
            self._load()
        except Exception as exc:
            self._log(f"ERR: ativação por palavra indisponível ({exc}); microfone segue sempre aberto.")
            return
        self._log(f"SYS: ativação por palavra pronta — diga '{self.word}'.")
        while True:
            self._process(self._queue.get())

    def _end_of_speech(self, pcm: bytes) -> bool:
        """VAD de energia: True após ~256 ms de silêncio que seguem ≥ ~190 ms de fala.

        O endpoint interno do Vosk 0.3.45 só fecha a frase ~1,6 s depois do fim da
        fala e não é configurável; ver _process.
        """
        import numpy as np

        samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32)
        rms = float(np.sqrt(np.mean(samples * samples))) if samples.size else 0.0
        if rms > max(300.0, 3.0 * self._noise_floor):
            self._speech_chunks += 1
            self._quiet_chunks = 0
            return False
        self._noise_floor = 0.95 * self._noise_floor + 0.05 * rms
        self._quiet_chunks += 1
        if self._speech_chunks >= 6 and self._quiet_chunks >= 8:
            self._speech_chunks = 0
            return True
        return False

    def _process(self, pcm: bytes) -> None:
        # Tempos de palavra do Vosk incluem o silêncio injetado antes desta frase.
        offset = self._injected_s
        if self._rec.AcceptWaveform(pcm):
            result = self._rec.Result()
            self._speech_chunks = 0
        elif self._end_of_speech(pcm):
            # Antecipa o endpoint injetando silêncio digital: o Vosk fecha a frase pelo
            # caminho normal (AcceptWaveform). FinalResult/Reset no meio do stream
            # abortam o processo inteiro no Vosk 0.3.45 (asserts do Kaldi).
            result = None
            for _ in range(60):  # até ~1,9 s de silêncio, processado em ~0,1 s
                self._injected_s += len(_SILENCE) / _BYTES_PER_SECOND
                if self._rec.AcceptWaveform(_SILENCE):
                    result = self._rec.Result()
                    break
            if result is None:
                return
        else:
            return
        for item in json.loads(result).get("result", []):
            if _fold(item.get("word")) == self.word and float(item.get("conf", 0)) >= self.min_conf:
                with self._lock:
                    self._detected_start = float(item.get("start", 0.0)) - offset
                    self._awake_until = time.monotonic() + self.awake_seconds
                return

    # ── lado do asyncio (O(1), sem bloquear) ─────────────────────────────
    @property
    def ready(self) -> bool:
        return self._rec is not None

    def is_awake(self) -> bool:
        # Até o modelo carregar (ou se falhar) o microfone fica aberto: nunca deixa o Rafael surdo.
        return not self.ready or time.monotonic() < self._awake_until

    def keep_awake(self) -> None:
        self._awake_until = time.monotonic() + self.awake_seconds

    def feed(self, pcm: bytes) -> None:
        """Recebe PCM enquanto dorme; a análise acontece na thread do Vosk."""
        with self._lock:
            now_s = self._fed_bytes / _BYTES_PER_SECOND
            self._preroll.append((now_s, pcm))
            self._fed_bytes += len(pcm)
            while self._preroll and self._preroll[0][0] < now_s - self.preroll_seconds:
                self._preroll.popleft()
        if self.ready:
            try:
                self._queue.put_nowait(pcm)
            except queue.Full:
                pass

    def poll(self) -> list[bytes] | None:
        """Depois de uma detecção, devolve uma vez o áudio desde o início da palavra."""
        with self._lock:
            start = self._detected_start
            if start is None:
                return None
            self._detected_start = None
            chunks = [pcm for t, pcm in self._preroll if t >= start - 0.3]
            self._preroll.clear()
        return chunks
