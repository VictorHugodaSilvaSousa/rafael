"""Ouvir localmente: áudio do PC (loopback WASAPI) e microfone, transcritos com Vosk.

* Nada de áudio é gravado em disco nem sai do PC; só o texto fica em memória.
* ``PcAudioListener``: o que está tocando no computador (vídeo, chamada, música) vira
  uma transcrição dos últimos minutos, para responder "o que eu estou ouvindo?".
* ``MicListener``: escuta o microfone e entrega frases que contêm a palavra de ativação
  ("Rafael"); ignora o próprio Rafael enquanto ele fala.

O loopback usa a biblioteca ``soundcard`` (o ``sounddevice`` 0.5.x não tem loopback).
O modelo Vosk pt (~31 MB) é baixado pelo próprio Vosk na primeira vez.
"""
from __future__ import annotations

import json
import threading
import time
import unicodedata
import warnings
from collections import deque
from typing import Callable, Iterator

SAMPLE_RATE = 16_000
BLOCK_FRAMES = 1_600          # 100 ms
TRANSCRIPT_SECONDS = 600      # guarda só os últimos 10 minutos
MAX_SEGMENTS = 400

_MODEL = None
_MODEL_LOCK = threading.Lock()


def _norm(text: str) -> str:
    raw = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(ch for ch in raw if not unicodedata.combining(ch))


def load_model(lang: str = "pt"):
    """Modelo Vosk compartilhado (carrega uma vez só)."""
    global _MODEL
    with _MODEL_LOCK:
        if _MODEL is None:
            from vosk import Model, SetLogLevel

            SetLogLevel(-1)
            _MODEL = Model(lang=lang)
        return _MODEL


def float_to_pcm16(block) -> bytes:
    """Bloco float32 [-1, 1] (frames x canais) → PCM16 mono little-endian."""
    import numpy as np

    data = np.asarray(block, dtype=np.float32)
    mono = data.mean(axis=1) if data.ndim == 2 else data
    return (np.clip(mono, -1.0, 1.0) * 32767).astype("<i2").tobytes()


def loopback_blocks(stop: threading.Event) -> Iterator[bytes]:
    """PCM16 mono 16 kHz do que está tocando no alto-falante padrão."""
    import soundcard

    warnings.filterwarnings("ignore", message="data discontinuity in recording")
    speaker = soundcard.default_speaker()
    mic = soundcard.get_microphone(id=str(speaker.name), include_loopback=True)
    with mic.recorder(samplerate=SAMPLE_RATE, channels=1, blocksize=BLOCK_FRAMES) as recorder:
        while not stop.is_set():
            yield float_to_pcm16(recorder.record(numframes=BLOCK_FRAMES))


def microphone_blocks(stop: threading.Event) -> Iterator[bytes]:
    """PCM16 mono 16 kHz do microfone padrão."""
    import soundcard
    from core.audio_devices import avoid_hands_free, is_hands_free

    mic = soundcard.default_microphone()
    if mic is None:
        raise RuntimeError("sem microfone")
    from core.audio_devices import configured_name

    wanted = configured_name("input").lower()  # ex.: "Headset" no config.json
    if wanted in {"headset", "auto"}:  # segue o headset que esta tocando
        from core.audio_devices import headset_id, is_hands_free

        ident = headset_id(soundcard.default_speaker().name)
        mics = [m for m in soundcard.all_microphones() if is_hands_free(m.name)]
        mic = next((m for m in mics if ident and headset_id(m.name) == ident), mics[0] if mics else mic)
    elif wanted:
        mic = next((m for m in soundcard.all_microphones() if wanted in m.name.lower()), mic)
    if avoid_hands_free() and is_hands_free(mic.name):  # opt-in: o Hands-Free abafa o fone Bluetooth
        mic = next((m for m in soundcard.all_microphones() if not is_hands_free(m.name)), mic)
    with mic.recorder(samplerate=SAMPLE_RATE, channels=1, blocksize=BLOCK_FRAMES) as recorder:
        while not stop.is_set():
            yield float_to_pcm16(recorder.record(numframes=BLOCK_FRAMES))


def transcribe_blocks(blocks: Iterator[bytes], model) -> Iterator[str]:
    """Frases finais do Vosk à medida que o áudio chega."""
    from vosk import KaldiRecognizer

    recognizer = KaldiRecognizer(model, SAMPLE_RATE)
    for pcm in blocks:
        if recognizer.AcceptWaveform(pcm):
            text = json.loads(recognizer.Result()).get("text", "").strip()
            if text:
                yield text
    final = json.loads(recognizer.FinalResult()).get("text", "").strip()
    if final:
        yield final


def buffered_blocks(blocks_fn: Callable[[threading.Event], Iterator[bytes]],
                    stop: threading.Event, max_seconds: int = 60) -> Iterator[bytes]:
    """Captura numa thread própria; quem consome (Vosk) pode demorar sem perder áudio.

    Ler e reconhecer na mesma thread fazia o Windows descartar amostras quando o Vosk
    levava mais de 100 ms numa frase ("data discontinuity") e o texto saía errado.
    """
    import queue

    pending: queue.Queue = queue.Queue(maxsize=max_seconds * 10)
    errors: list[BaseException] = []
    done = object()

    def produce() -> None:
        try:
            for pcm in blocks_fn(stop):
                try:
                    pending.put_nowait(pcm)
                except queue.Full:
                    pending.get_nowait()  # atrasou demais: joga fora o mais antigo
                    pending.put_nowait(pcm)
        except (OSError, RuntimeError, ImportError, ValueError) as exc:
            errors.append(exc)
        finally:
            pending.put(done)

    producer = threading.Thread(target=produce, daemon=True, name="rafael-audio-capture")
    producer.start()
    while True:
        item = pending.get()
        if item is done:
            break
        yield item
    if errors:
        raise errors[0]


class _Listener:
    """Base: uma thread lendo uma fonte de áudio e transcrevendo."""

    name = "listener"

    def __init__(self, blocks_fn: Callable[[threading.Event], Iterator[bytes]] | None = None,
                 model_fn: Callable[[], object] = load_model):
        self._blocks_fn = blocks_fn or self.default_blocks
        self._model_fn = model_fn
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.error = ""

    @staticmethod
    def default_blocks(stop: threading.Event) -> Iterator[bytes]:
        raise NotImplementedError

    @property
    def active(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> bool:
        if self.active:
            return True
        self._stop.clear()
        self.error = ""
        self._thread = threading.Thread(target=self._run, daemon=True, name=f"rafael-{self.name}")
        self._thread.start()
        return True

    def stop(self, wait: float = 2.0) -> None:
        """Para e espera a thread entregar a última frase (FinalResult do Vosk)."""
        self._stop.set()
        thread = self._thread
        if thread is not None and thread is not threading.current_thread():
            thread.join(wait)

    def _run(self) -> None:
        try:
            model = self._model_fn()
            for text in transcribe_blocks(buffered_blocks(self._blocks_fn, self._stop), model):
                self.on_text(text)
        except (OSError, RuntimeError, ImportError, ValueError, IndexError, AttributeError) as exc:
            self.error = f"{type(exc).__name__}: {exc}"[:200]
            print(f"[Ears] {self.name} parou: {self.error}")

    def on_text(self, text: str) -> None:
        raise NotImplementedError


class PcAudioListener(_Listener):
    name = "pc-audio"
    default_blocks = staticmethod(loopback_blocks)

    def __init__(self, *args, clock: Callable[[], float] = time.time, **kwargs):
        super().__init__(*args, **kwargs)
        self._clock = clock
        self._segments: deque[tuple[float, str]] = deque(maxlen=MAX_SEGMENTS)
        self._lock = threading.Lock()

    def on_text(self, text: str) -> None:
        with self._lock:
            self._segments.append((self._clock(), text))

    def transcript(self, seconds: float = 120) -> str:
        now = self._clock()
        window = max(5.0, min(float(seconds or 120), TRANSCRIPT_SECONDS))
        with self._lock:
            return " ".join(text for at, text in self._segments if now - at <= window)

    def clear(self) -> None:
        with self._lock:
            self._segments.clear()


class MicListener(_Listener):
    name = "microphone"
    default_blocks = staticmethod(microphone_blocks)

    def __init__(self, on_command: Callable[[str], None], *args, wake_word: str = "rafael",
                 is_muted: Callable[[], bool] = lambda: False,
                 is_speaking: Callable[[], bool] = lambda: False,
                 extra_wakes: tuple[str, ...] = (), always_listen: bool = False, follow_up_seconds: float = 20.0,
                 **kwargs):
        super().__init__(*args, **kwargs)
        self._on_command = on_command
        self._always_listen = bool(always_listen)  # sem palavra de ativação: toda fala vira comando
        self._follow_up = float(follow_up_seconds)  # depois de um comando ou resposta, dispensa a palavra por este tempo
        self._active_until = 0.0
        self._wake = _norm(wake_word).strip()
        self._extra_wakes = tuple(w for w in (_norm(x).strip() for x in extra_wakes) if w)
        self._is_muted = is_muted
        self._is_speaking = is_speaking

    def command_from(self, text: str) -> str:
        """Frase depois da palavra de ativação; vazio se ela não apareceu."""
        normalized = _norm(text)
        if not self._wake:
            return text.strip()
        index = normalized.find(self._wake)
        if index < 0:
            # nome de agente no começo da frase ("Edith, posso apagar isso?"): a frase inteira segue para o roteador
            if any(normalized.startswith(w) for w in self._extra_wakes):
                return text.strip()
            return ""
        return text[index + len(self._wake):].strip(" ,.!?")

    def _run(self) -> None:
        """Sem microfone (ou ele caiu), tenta de novo a cada 15 s: ligar o fone depois funciona sem reiniciar."""
        while not self._stop.is_set():
            super()._run()
            if self._stop.wait(15):
                return

    def on_text(self, text: str) -> None:
        if self._is_muted():
            return
        now = time.monotonic()
        if self._is_speaking():
            self._active_until = now + self._follow_up  # a conversa continua depois que ele termina de falar
            return  # é a própria voz do Rafael saindo da caixa
        command = self.command_from(text)
        if not command and (self._always_listen or now < self._active_until):
            command = text.strip(" ,.!?")
            if len(command) < 3:  # ruído solto ("é", "hm")
                command = ""
        if command:
            self._active_until = now + self._follow_up
            self._on_command(command)
