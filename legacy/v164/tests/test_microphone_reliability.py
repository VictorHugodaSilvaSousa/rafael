from pathlib import Path
import asyncio

ROOT = Path(__file__).resolve().parents[1]
SOURCE = (ROOT / 'main.py').read_text(encoding='utf-8')


def test_microphone_capture_is_independent_from_output_mute():
    listen = SOURCE.split('async def _listen_audio', 1)[1].split('async def _receive_audio', 1)[0]
    assert 'not self.ui.muted' not in listen
    assert 'microphone capture' in listen.lower()


def test_microphone_stream_uses_low_latency_and_watchdog():
    listen = SOURCE.split('async def _listen_audio', 1)[1].split('async def _receive_audio', 1)[0]
    assert 'latency="low"' in listen
    assert 'microfone não entregou dados' in listen
    assert 'callback do microfone parou' in listen


def test_microphone_device_is_optional_and_configurable():
    assert 'def _microphone_device' in SOURCE
    helper = SOURCE.split('def _microphone_device', 1)[1].split('def _log_microphone_inventory', 1)[0]
    assert 'microphone_device' in helper
    assert 'return None' in helper
