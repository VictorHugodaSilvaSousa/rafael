"""Quando o Gemini Live ou a rede local falham: a ilha explica o silêncio, a sessão renova sem erro 1008 e o Rafael avisa em vez de
ficar mudo. Não usa asyncio de verdade nem rede: roda mesmo com o loopback do Windows quebrado."""
import asyncio
import os
import socket
import time
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

_APP = None


def qapp():
    """Guarda a QApplication numa variável: sem isso o Python a destrói na hora e o Qt aborta o processo em silêncio."""
    global _APP
    from PyQt6.QtWidgets import QApplication

    _APP = QApplication.instance() or QApplication([])
    return _APP


def drive(coroutine):
    """Roda uma corrotina que só espera por asyncio.sleep (trocado por um sleep instantâneo), sem criar laço de eventos."""
    try:
        coroutine.send(None)
    except StopIteration as stop:
        return stop.value
    raise AssertionError("a corrotina esperou algo que não é sleep")


def test_island_explains_silence_instead_of_showing_dots_forever():
    import ui_island

    qapp()
    sent = []
    island = ui_island.Island("Rafael", on_send=sent.append, media_reader=lambda: {})
    island.input.setText("abre o google")
    island._send()
    assert sent == ["abre o google"] and island.reply_lbl.text() == "Pensando…" and island._waiting_since > 0
    island.on_log("NET: Não consegui conectar ao Gemini Live; tento de novo em 12 s.")
    assert "Aviso: Não consegui conectar" in island.status_lbl.text() and island._alert == ""
    island._waiting_since = time.monotonic() - 15  # passaram 15 s sem resposta
    island._check_waiting()
    assert "Sem resposta há 15 s" in island.reply_lbl.text() and "Não consegui conectar" in island.reply_lbl.text()
    island.on_log("ERR: Rede local do Windows quebrada (127.0.0.1 inalcançável): o Rafael não consegue iniciar.")
    assert island.status_lbl.text().startswith("Erro:") and island._alert.startswith("⚠")
    assert island.pill.text().startswith("⚠")  # erro grave aparece na pílula mesmo com a ilha fechada
    island.on_log("Rafael: Pronto, abri o Google.")  # a resposta chegou: some o aviso, o alerta e o relógio
    assert island._waiting_since == 0.0 and island.status_lbl.text() == "" and island._alert == ""
    assert "abri o Google" in island.reply_lbl.text() and not island.pill.text().startswith("⚠")
    island._check_waiting()
    assert "abri o Google" in island.reply_lbl.text()
    island._waiting_since = time.monotonic() - 200  # desistiu de esperar: não fica atualizando para sempre
    island._check_waiting()
    assert island._waiting_since == 0.0


def test_pill_shows_alert_before_music_and_clock():
    import ui_island

    assert ui_island.pill_text({"title": "x", "playing": True}, "IDLE", alert="⚠  sem rede") == "⚠  sem rede"
    assert ui_island.pill_text({"title": "x", "playing": True}, "IDLE").startswith("♪")


def make_core():
    import main

    class UI:
        def __init__(self):
            self.logs = []

        def write_log(self, message):
            self.logs.append(message)

    core = object.__new__(main.JarvisLive)
    core.ui = UI()
    core._session_stop_event = asyncio.Event()
    core.audio_in_queue = asyncio.Queue()
    return core


def test_goaway_renews_the_session_after_the_last_sentence_without_counting_a_failure(monkeypatch):
    core = make_core()
    core._live_transport_state = "draining"
    core.audio_in_queue.put_nowait(b"pcm")
    slept = []

    async def fake_sleep(seconds):
        slept.append(seconds)
        if core.audio_in_queue.qsize():
            core.audio_in_queue.get_nowait()  # a fala tocou durante a espera

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    drive(core._renew_after_goaway())
    assert len(slept) >= 2 and 0.05 in slept  # esperou a fila de áudio esvaziar e deu uma folga final
    assert core._session_stop_event.is_set() and core._live_planned_renewal and "planejado" in core.ui.logs[-1]
    assert core._renewing is False


def test_no_renewal_when_the_session_is_not_draining(monkeypatch):
    core = make_core()
    core._live_transport_state = "connected"

    async def fake_sleep(seconds):
        return None

    monkeypatch.setattr(asyncio, "sleep", fake_sleep)
    drive(core._renew_after_goaway())
    assert not core._session_stop_event.is_set() and not getattr(core, "_live_planned_renewal", False)


def test_connection_failure_message_is_in_portuguese():
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert "Bağlantı" not in source and "VPN gerekiyor" not in source
    assert "Não consegui conectar ao Gemini Live" in source


# ------------------------------------------------------------------ rede local do Windows
def test_loopback_check_is_false_on_a_broken_stack_and_never_raises(monkeypatch):
    from core import net_health

    class Broken:
        def __init__(self, *a, **k):
            pass

        def bind(self, *a):
            pass

        def listen(self, *a):
            pass

        def getsockname(self):
            return ("127.0.0.1", 1)

        def settimeout(self, *a):
            pass

        def connect(self, *a):
            raise OSError(10051, "Uma operação de soquete foi tentada em uma rede inacessível")

        def close(self):
            pass

    monkeypatch.setattr(net_health.socket, "socket", Broken)
    assert net_health.loopback_ok(timeout=0.1) is False
    assert "127.0.0.1" in net_health.SHORT and "administrador" in net_health.FIX.lower() and "netsh int ip reset" in net_health.TOAST


def test_loopback_check_is_true_when_the_stack_is_healthy(monkeypatch):
    from core import net_health

    class Healthy:
        def __init__(self, *a, **k):
            self.closed = False

        def bind(self, *a):
            pass

        def listen(self, *a):
            pass

        def getsockname(self):
            return ("127.0.0.1", 1)

        def settimeout(self, *a):
            pass

        def connect(self, *a):
            pass

        def accept(self):
            return Healthy(), ("127.0.0.1", 2)

        def close(self):
            self.closed = True

    monkeypatch.setattr(net_health.socket, "socket", Healthy)
    assert net_health.loopback_ok(timeout=0.1) is True


def test_runner_warns_and_waits_instead_of_hanging_silently():
    source = (Path(__file__).resolve().parents[1] / "main.py").read_text(encoding="utf-8")
    assert "loopback_ok" in source and "ui.write_log(\"ERR: \" + SHORT)" in source
    assert source.index("loopback_ok()") < source.index("asyncio.run(jarvis.run())")  # o teste vem antes de criar o laço
