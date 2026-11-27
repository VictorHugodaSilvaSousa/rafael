from __future__ import annotations

import asyncio
import threading


def test_system_audio_requires_confirmation(monkeypatch):
    import actions.system_audio_capture as mod
    result = mod.system_audio_control("start", confirmed=False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True


def test_system_audio_status_does_not_start(monkeypatch):
    import actions.system_audio_capture as mod
    result = mod.system_audio_control("status")
    assert result["ok"] is True
    assert "active" in result


def test_system_audio_does_not_require_asyncio_queue_from_callback():
    import pytest
    pytest.importorskip("PyQt6")
    import main
    j = main.JarvisLive.__new__(main.JarvisLive)
    j._system_audio_active = True
    j._speaking_lock = threading.Lock()
    j._is_speaking = False
    j._system_audio_buffer = bytearray()
    j._system_audio_buffer_lock = threading.Lock()
    j._system_audio_buffer_max = 16000
    j._system_audio_gain = 0.55
    mic = (b"\x10\x00" * 512)
    system = (b"\x20\x00" * 512)
    j._mic_ring = __import__("collections").deque([mic], maxlen=24)
    j._mic_ring_lock = threading.Lock()
    j._mic_ready_event = None
    j._enqueue_system_audio_chunk(system)
    chunk = asyncio.run(j._next_audio_source_chunk())
    assert chunk["source"] == "duplex"
    assert len(chunk["data"]) == len(mic)


def test_system_audio_requires_confirmed_stop():
    import actions.system_audio_capture as mod
    result = mod.system_audio_control("stop", confirmed=False)
    assert result["ok"] is False
    assert result["requires_confirmation"] is True
