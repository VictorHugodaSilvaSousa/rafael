"""Audição local: transcrição do PC, microfone com palavra de ativação, captura em fila."""
import threading
import time

import pytest

from actions import pc_audio as pa
from core import human_approval
from core import local_ears as le


def _fake_source(texts, delay=0.0):
    """Fonte de 'áudio' que entrega um bloco por texto (o reconhecedor falso repete o texto)."""
    def blocks(stop):
        for text in texts:
            if stop.is_set():
                return
            time.sleep(delay)
            yield text.encode("utf-8")
    return blocks


@pytest.fixture(autouse=True)
def fake_vosk(monkeypatch):
    def transcribe(blocks, model):
        for pcm in blocks:
            yield pcm.decode("utf-8")
    monkeypatch.setattr(le, "transcribe_blocks", transcribe)
    yield
    pa.set_listener(None)


def _wait(listener, timeout=3):
    end = time.monotonic() + timeout
    while listener.active and time.monotonic() < end:
        time.sleep(0.01)


def test_pc_listener_keeps_a_time_window():
    clock = {"t": 1000.0}
    listener = le.PcAudioListener(blocks_fn=_fake_source(["primeira frase", "segunda frase"]),
                                  model_fn=lambda: None, clock=lambda: clock["t"])
    listener.start()
    _wait(listener)
    assert listener.transcript(60) == "primeira frase segunda frase"
    clock["t"] += 300
    assert listener.transcript(120) == ""
    assert "primeira" in listener.transcript(600)
    listener.clear()
    assert listener.transcript(600) == ""


def test_buffered_capture_does_not_block_on_slow_consumer():
    stop = threading.Event()
    produced = []

    def blocks(stop):
        for i in range(30):
            produced.append(i)
            yield bytes([i])

    got = []
    for item in le.buffered_blocks(blocks, stop):
        time.sleep(0.005)  # consumidor lento (Vosk)
        got.append(item)
    assert len(produced) == 30 and len(got) == 30


def test_buffered_capture_reraises_source_errors():
    def broken(stop):
        yield b"x"
        raise OSError("dispositivo removido")

    with pytest.raises(OSError, match="removido"):
        list(le.buffered_blocks(broken, threading.Event()))


def test_listener_records_errors_instead_of_crashing():
    def broken(stop):
        raise OSError("sem alto-falante")
        yield b""  # pragma: no cover

    listener = le.PcAudioListener(blocks_fn=broken, model_fn=lambda: None)
    listener.start()
    _wait(listener)
    assert "sem alto-falante" in listener.error


def test_mic_only_forwards_phrases_with_wake_word():
    commands = []
    mic = le.MicListener(commands.append, blocks_fn=_fake_source(
        ["bom dia pessoal", "rafael que horas são", "ok Rafael, abra o bloco de notas"]), model_fn=lambda: None)
    mic.start()
    _wait(mic)
    assert commands == ["que horas são", "abra o bloco de notas"]


def test_mic_ignores_own_voice_and_mute():
    commands = []
    speaking = {"on": True}
    mic = le.MicListener(commands.append, blocks_fn=_fake_source(["rafael isso é eco"]), model_fn=lambda: None,
                         is_speaking=lambda: speaking["on"])
    mic.start()
    _wait(mic)
    muted = le.MicListener(commands.append, blocks_fn=_fake_source(["rafael mudo"]), model_fn=lambda: None,
                           is_muted=lambda: True)
    muted.start()
    _wait(muted)
    assert commands == []


def test_float_to_pcm16_downmixes_and_clips():
    import numpy as np

    pcm = le.float_to_pcm16(np.array([[2.0, 0.0], [-1.0, -1.0]], dtype=np.float32))
    assert np.frombuffer(pcm, dtype="<i2").tolist() == [32767, -32767]


def test_pc_audio_skill_flow():
    pa.set_listener(le.PcAudioListener(blocks_fn=_fake_source(["o professor disse que a prova é sexta"], delay=0.01),
                                       model_fn=lambda: None))
    assert pa.pc_audio({"action": "transcript"})["ok"] is False  # ainda desligado
    assert pa.pc_audio({"action": "start"})["requires_confirmation"]
    assert pa.pc_audio({"action": "start", "confirmed": True})["listening"] is True
    _wait(pa._listener())
    result = pa.pc_audio({"action": "transcript", "seconds": 60})
    assert result["ok"] and "prova é sexta" in result["transcript"]
    assert pa.pc_audio({"action": "stop"})["listening"] is False
    assert pa._listener().transcript(600) == ""  # parar apaga a transcrição


def test_pc_audio_start_goes_through_approval():
    human_approval.revoke_grants()
    asked = []
    decision = human_approval.gate_tool_call("pc_audio", {"action": "start", "confirmed": True},
                                             lambda text, timeout: asked.append(text) or False)
    assert decision.allowed is False and asked


def test_gemini_capture_uses_soundcard_loopback(monkeypatch):
    from actions import system_audio_capture as sac

    got = []
    pytest.importorskip("soundcard")
    monkeypatch.setattr(le, "loopback_blocks", lambda stop: iter([b"a", b"b"]))
    monkeypatch.setattr(sac, "_OS", "Windows")
    monkeypatch.setattr(sac, "sd", object())
    sac._STOP.clear()
    sac._capture_loop("", got.append)
    assert got == [b"a", b"b"] and sac._STATE["backend"] == "WASAPI loopback (soundcard)"


def test_mic_always_listen_needs_no_wake_word():
    commands = []
    mic = le.MicListener(commands.append, blocks_fn=_fake_source(["que horas são", "é"]), model_fn=lambda: None, always_listen=True)
    mic.start()
    _wait(mic)
    assert commands == ["que horas são"]  # ruído de uma letra não vira comando


def test_mic_follow_up_window_skips_wake_word_after_a_command():
    commands = []
    mic = le.MicListener(commands.append, blocks_fn=_fake_source(["falando sem chamar", "rafael abre o bloco", "e agora abre a calculadora"]),
                         model_fn=lambda: None)
    mic.start()
    _wait(mic)
    assert commands == ["abre o bloco", "e agora abre a calculadora"]
