"""Rafael sem microfone: o ouvinte local tenta de novo e nunca derruba a thread."""
import threading
import time

from core.local_ears import MicListener


def test_listener_survives_missing_microphone_and_recovers(monkeypatch):
    calls = {"n": 0}
    heard = []

    def blocks(stop):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("sem microfone")
        yield b"\x00\x00" * 1600

    listener = MicListener(heard.append, blocks_fn=blocks, model_fn=lambda: object())
    monkeypatch.setattr("core.local_ears.transcribe_blocks", lambda blocks, model: iter(["rafael que horas sao"]))
    waits = []
    monkeypatch.setattr(threading.Event, "wait", lambda self, timeout=None: (waits.append(timeout), calls["n"] >= 2 or self.is_set())[1])
    listener.start()
    deadline = time.time() + 5
    while time.time() < deadline and not heard:
        time.sleep(0.05)
    listener.stop()
    assert heard and heard[0] == "que horas sao" and 15 in waits


def test_stop_ends_retry_loop():
    listener = MicListener(lambda t: None, blocks_fn=lambda stop: (_ for _ in ()).throw(RuntimeError("sem microfone")),
                           model_fn=lambda: object())
    listener.start()
    time.sleep(0.2)
    listener.stop(wait=3)
    assert not listener.active
