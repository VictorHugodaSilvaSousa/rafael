import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

CHUNK = bytes(1024)  # 32 ms de PCM 16 kHz


class _FakeRec:
    """Stands in for vosk.KaldiRecognizer: returns a final result on chunk b'W'."""

    def __init__(self, words):
        self.words = words

    def AcceptWaveform(self, pcm):
        return pcm == b"W"

    def Result(self):
        return json.dumps({"result": self.words})


def _gate(monkeypatch, words=None):
    from core import wake_word

    monkeypatch.setattr(wake_word.WakeWordGate, "_run", lambda self: None)
    gate = wake_word.WakeWordGate(word="Rafaél", awake_seconds=0.2, log=lambda *_: None)
    if words is not None:
        gate._rec = _FakeRec(words)
    return gate


def _feed_and_process(gate, pcm):
    gate.feed(pcm)
    gate._process(pcm)


def test_gate_stays_open_until_model_is_ready(monkeypatch):
    gate = _gate(monkeypatch)
    assert gate.is_awake()  # sem modelo: nunca deixa o Rafael surdo
    gate.feed(CHUNK)
    assert gate.poll() is None


def test_gate_wakes_and_resends_audio_from_word_start(monkeypatch):
    # "rafael" começa em 0,64 s; com folga de 0,3 s o reenvio começa em 0,34 s = bloco 11 (de 0 a 40).
    gate = _gate(monkeypatch, [{"word": "rafael", "conf": 0.73, "start": 0.64}])
    assert not gate.is_awake()
    for _ in range(40):
        _feed_and_process(gate, CHUNK)
    assert gate.poll() is None
    _feed_and_process(gate, b"W")
    assert gate.is_awake()
    chunks = gate.poll()
    assert chunks[-1] == b"W" and len(chunks) == 30
    assert gate.poll() is None  # entregue uma vez só
    time.sleep(0.25)
    assert not gate.is_awake()


def test_similar_word_or_low_confidence_does_not_wake(monkeypatch):
    gate = _gate(monkeypatch, [{"word": "rafaela", "conf": 1.0, "start": 0.0},
                               {"word": "rafael", "conf": 0.2, "start": 0.5}])
    _feed_and_process(gate, b"W")
    assert not gate.is_awake() and gate.poll() is None


def test_silence_injection_closes_phrase_early_and_keeps_timeline(monkeypatch):
    """Após ~256 ms de silêncio real, injeta silêncio digital até o Vosk fechar a frase."""
    import numpy as np
    from core import wake_word

    class Rec:
        def __init__(self):
            self.silences = 0

        def AcceptWaveform(self, pcm):
            if pcm is wake_word._SILENCE:
                self.silences += 1
                return self.silences == 3  # endpoint após 3 blocos injetados
            return False

        def Result(self):
            # 2 s de silêncio injetado antes desta frase deslocam o relógio do Vosk.
            return json.dumps({"result": [{"word": "rafael", "conf": 0.73, "start": 2.0 + 0.32}]})

    gate = _gate(monkeypatch)
    gate._rec = Rec()
    gate._injected_s = 2.0
    loud = (np.ones(512, np.int16) * 2000).tobytes()
    for _ in range(10):
        _feed_and_process(gate, CHUNK)   # 0,00–0,32 s silêncio
    for _ in range(10):
        _feed_and_process(gate, loud)    # fala
    for _ in range(7):
        _feed_and_process(gate, CHUNK)
    assert gate._detected_start is None  # ainda não completou 256 ms de silêncio
    _feed_and_process(gate, CHUNK)       # 8º bloco quieto → injeta
    assert abs(gate._detected_start - 0.32) < 1e-9 and gate.is_awake()
    assert abs(gate._injected_s - (2.0 + 3 * 0.032)) < 1e-9


def test_preroll_is_bounded(monkeypatch):
    gate = _gate(monkeypatch)
    for _ in range(1000):  # 32 s de áudio
        gate.feed(CHUNK)
    assert len(gate._preroll) <= int(gate.preroll_seconds / 0.032) + 2


def test_schedule_review_saves_card_and_creates_reminder(monkeypatch, tmp_path):
    from actions import study_coach as module
    import actions.reminder as reminder_module

    monkeypatch.setattr(module, "_STATE", tmp_path / "study.json")
    calls = []
    monkeypatch.setattr(reminder_module, "reminder", lambda params, player=None: calls.append(params) or "ok")

    result = module.study_coach({"action": "schedule_review", "topic": "Frações",
                                 "question": "1/2 + 1/3?", "answer": "5/6", "days": 2, "time": "18:30"})
    assert result["ok"] and result["reminder"] == "ok"
    assert result["card"]["front"] == "1/2 + 1/3?" and result["card"]["back"] == "5/6"
    assert result["review_at"].endswith("18:30:00")
    assert calls[0]["time"] == "18:30" and "Frações" in calls[0]["message"]
    assert not module.study_coach({"action": "schedule_review", "topic": "x", "time": "tarde"})["ok"]
