"""Sem microfone no Windows: avisa uma vez com a causa e espera, sem loop de reinício."""
import asyncio

import main


class _UI:
    def __init__(self):
        self.logs = []

    def write_log(self, message):
        self.logs.append(str(message))


def test_missing_microphone_is_reported_once_and_not_restarted(monkeypatch):
    core = object.__new__(main.JarvisLive)
    core.ui = _UI()
    core._session_stop_event = None
    core._mic_restart_count = 0
    core._mic_callback_blocks = 0
    core._mic_input_overflows = 0
    monkeypatch.setattr(main, "_AUDIO", True)
    monkeypatch.setattr(main.JarvisLive, "_log_microphone_inventory", lambda self: None)
    monkeypatch.setattr(main.JarvisLive, "_microphone_device", lambda self: None)
    monkeypatch.setattr(main.JarvisLive, "_microphone_present", staticmethod(lambda device: False))
    checks = {"n": 0}

    def windows_has_mic():
        checks["n"] += 1
        return checks["n"] >= 2  # o fone é conectado depois

    monkeypatch.setattr(main.JarvisLive, "_windows_has_microphone", staticmethod(windows_has_mic))
    opened = []
    monkeypatch.setattr(main.sd, "InputStream", lambda **kw: opened.append(kw))
    sleeps = {"n": 0}
    real_sleep = asyncio.sleep

    async def fake_sleep(seconds):
        sleeps["n"] += 1
        if sleeps["n"] > 25:  # 10 sleeps de 1 s (silencio de keepalive) por rodada de espera
            raise asyncio.CancelledError
        await real_sleep(0)

    monkeypatch.setattr(main.asyncio, "sleep", fake_sleep)
    try:
        asyncio.run(core._listen_audio())
    except asyncio.CancelledError:
        pass
    assert opened == []  # não fica tentando abrir stream sem aparelho
    assert core._mic_restart_count == 0
    assert sum("nenhum microfone ativo" in line for line in core.ui.logs) == 1
    assert sum("microfone detectado" in line for line in core.ui.logs) == 1
    assert not any("tentando recuperar" in line for line in core.ui.logs)
