from config_helpers import runtime_source
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = runtime_source(ROOT)


def test_gemini31_uses_documented_audio_baseline_without_optional_voice_setup():
    block = SOURCE.split("def _build_config", 1)[1].split("async def _execute_tool", 1)[0]
    assert '"response_modalities": ["AUDIO"]' in block
    assert 'if not model_for_config.startswith("gemini-3.1"):' in block
    assert 'config_kwargs["speech_config"]' in block


def test_gemini31_audio_vad_optional_fields_are_not_sent():
    block = SOURCE.split("def _build_config", 1)[1].split("async def _execute_tool", 1)[0]
    assert 'not model_for_config.startswith("gemini-3.1")' in block


def test_1007_from_gemini31_falls_back_to_supported_native_audio_model():
    # O fallback roda ANTES do ramo terminal de 1007 (para o 3.1 não cair direto no modo
    # texto); o ramo `if _is_invalid_live_payload_error(err_str):` é o da 2ª recusa.
    block = SOURCE.split("active_for_fallback = (", 1)[1].split("# Live API policy", 1)[0]
    assert 'active_for_fallback.casefold().startswith("gemini-3.1")' in block
    assert "_is_invalid_live_payload_error(err_str)" in block
    assert 'gemini-2.5-flash-native-audio-preview-12-2025' in block
    assert "tentando Gemini 2.5" in block


def test_active_live_model_is_used_for_connection():
    assert 'client.aio.live.connect(model=self._active_live_model, config=config)' in SOURCE
    assert 'self._active_live_model = active_model.removeprefix("models/")' in SOURCE
