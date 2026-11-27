from config_helpers import runtime_source
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def test_audio_latency_limits_are_bounded():
    import main

    assert main.CHUNK_SIZE == 512
    assert main.MIC_QUEUE_MAX <= 64
    assert main.PLAYBACK_QUEUE_MAX <= 128
    # O player mantém ~700 ms de prefill e até ~5 s de margem para absorver jitter
    # sem descartar áudio já recebido.
    assert main.PLAYBACK_PREFILL_BYTES == 14400
    assert main.PLAYBACK_BUFFER_BYTES == 240000
    assert "to_thread(stream.write" not in runtime_source(ROOT)


def test_removed_features_are_not_in_active_core_or_config():
    main_source = runtime_source(ROOT)
    config_source = (ROOT / "config" / "api_keys.example.json").read_text(encoding="utf-8")
    for token in ("vision_interactions", "network_sentinel", "mood_enabled", "gestures_enabled"):
        assert token not in main_source
        assert token not in config_source


def test_startup_music_is_not_loaded_or_registered_by_default():
    import main

    source = runtime_source(ROOT)
    assert "start_if_enabled" not in source
    assert '"name": "startup_music"' not in source
    assert "callback=_callback" in source


def test_lite_ui_has_cpu_saving_guards():
    source = (ROOT / "ui.py").read_text(encoding="utf-8")
    assert "_HUD_WAVEFORM_COUNT" in source
    assert "_HUD_ANTIALIAS" in source
    assert "if not _LITE_MODE:\n            self._anim_tmr.start(80)" in source
    assert "self._proc_sample_at" in source


def test_visual_log_has_memory_guards_without_touching_audio_source():
    source = (ROOT / "ui.py").read_text(encoding="utf-8")
    assert "document().setMaximumBlockCount(500)" in source
    assert "if len(self._queue) >= 64" in source
    assert "PLAYBACK_BLOCK_SIZE" not in source


def test_session_history_is_bounded_without_changing_audio_contract():
    import main

    instance = object.__new__(main.JarvisLive)
    instance._session_log = []
    for index in range(120):
        instance._append_session_line(f"turn-{index}")

    assert len(instance._session_log) == 80
    assert instance._session_log[0] == "turn-40"
    assert instance._session_log[-1] == "turn-119"
    assert main.PLAYBACK_BLOCK_SIZE == 2048
    assert main.CHUNK_SIZE == 512


def test_audio_queue_drops_oldest_chunk_when_full():
    import collections
    import threading

    import main

    class Dummy:
        _mic_ring = collections.deque(maxlen=1)  # anel limitado do microfone
        _mic_ring_lock = threading.Lock()
        _mic_ready_event = None
        _loop = None

    dummy = Dummy()
    main.JarvisLive._enqueue_mic_chunk(dummy, b"old")
    main.JarvisLive._enqueue_mic_chunk(dummy, b"new")
    assert list(dummy._mic_ring) == [b"new"]


def test_voice_interrupt_defaults_and_bounds_are_local():
    import main

    import core.live_runtime_config as runtime

    original_loader = runtime._load_runtime_config
    try:
        runtime._load_runtime_config = lambda: {
            "voice_interrupt": {
                "enabled": True,
                "rms_threshold": 10,
                "required_blocks": 99,
                "cooldown_ms": 1,
            }
        }
        options = main._voice_interrupt_options()
    finally:
        runtime._load_runtime_config = original_loader

    assert options == {
        "enabled": True,
        "rms_threshold": 200,
        "required_blocks": 16,
        "cooldown_ms": 200,
    }


def test_pcm16_rms_is_local_and_ignores_an_incomplete_sample():
    import struct
    import main

    assert main._rms_pcm16(b"") == 0
    assert main._rms_pcm16(struct.pack("<4h", 1000, -1000, 1000, -1000)) == 1000
    assert main._rms_pcm16(struct.pack("<2h", 300, -300) + b"\x7f") == 300


def test_voice_interrupt_uses_existing_cancel_path_without_pcm_changes():
    source = runtime_source(ROOT)

    assert "data = indata.tobytes()" in source
    assert "energy = _rms_pcm16(data)" in source
    assert "import audioop" not in source
    assert "loop.call_soon_threadsafe(self.interrupt)" in source
    assert "jarvis_speaking and not self._phone_active" in source
    assert "voice_interrupt" not in source[source.index("PLAYBACK_BLOCK_SIZE"):source.index("PLAYBACK_BLOCK_SIZE") + 100]
    import main
    assert main.CHUNK_SIZE == 512
    assert main.PLAYBACK_BLOCK_SIZE == 2048
