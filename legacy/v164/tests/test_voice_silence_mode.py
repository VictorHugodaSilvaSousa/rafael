from config_helpers import runtime_source
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = runtime_source(ROOT)


def test_voice_control_has_silence_and_resume_phrases():
    assert '"fique em silencio"' in SOURCE
    assert '"nao quero falar com voce"' in SOURCE
    assert '"volte a falar"' in SOURCE
    assert '"pode responder por voz"' in SOURCE


def test_silence_mode_only_controls_output_voice():
    assert "_voice_silenced      = False" in SOURCE
    assert "self._set_voice_silenced" in SOURCE
    assert "self._microphone_muted" not in SOURCE
    assert "microfone continua ativo" in SOURCE


def test_receive_path_detects_spoken_silence_and_resume():
    receive = SOURCE.split("async def _receive_audio", 1)[1].split("async def _play_audio", 1)[0]
    assert "intent = self._voice_control_intent(txt)" in receive
    assert 'intent == "silence"' in receive
    assert 'intent == "resume"' in receive


def test_playback_discards_audio_while_silenced():
    playback = SOURCE.split("async def _play_audio", 1)[1].split("# ── Morning briefing", 1)[0]
    assert "if self._voice_silenced:" in playback
    assert "self._drain_audio_queue()" in playback
    assert "self.set_speaking(False)" in playback
