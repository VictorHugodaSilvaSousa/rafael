from pathlib import Path


def test_main_tracks_resumption_handle_and_goaway():
    text = Path("main.py").read_text(encoding="utf-8")
    assert "session_resumption_update" in text
    assert "_live_resumption_handle" in text
    assert "contexto" in text.lower()
    assert "self.session = None" in text


def test_runtime_enables_resumption_by_default():
    text = Path("core/live_runtime_config.py").read_text(encoding="utf-8")
    assert 'cfg.get("live_session_resumption", True)' in text
