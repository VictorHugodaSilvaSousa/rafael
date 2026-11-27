from config_helpers import runtime_source
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_google_genai_pin_is_current_for_this_build():
    for name in ("requirements.txt", "requirements-lite.txt"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "google-genai>=2.22.0,<2.23" in text


def test_live_runtime_banner_is_process_scoped():
    text = runtime_source(ROOT)
    assert "_live_runtime_banner_printed = False" in text
    assert "if not self._live_runtime_banner_printed:" in text


def test_minimal_1007_keeps_server_reason_visible():
    text = runtime_source(ROOT)
    assert "Diagnóstico:" in text
    assert "O modo local de texto continua disponível" in text
