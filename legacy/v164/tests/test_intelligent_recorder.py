from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from actions import intelligent_recorder as ir


def test_confirmation_required():
    result = ir.start(confirmed=False)
    assert result["requires_confirmation"] is True
    assert result["ok"] is False


def test_rank_highlights_uses_audio_and_scene():
    rows = [
        {"second": 10, "mic_rms": 900.0, "system_rms": 800.0, "scene": 0.3},
        {"second": 30, "mic_rms": 40.0, "system_rms": 30.0, "scene": 0.01},
        {"second": 50, "mic_rms": 100.0, "system_rms": 1200.0, "scene": 0.5},
    ]
    highlights = ir._rank_highlights(rows, 60)
    assert highlights
    assert any("atividade de microfone" in x["reasons"] for x in highlights)
    assert any("áudio do computador" in x["reasons"] for x in highlights)


def test_report_is_local_only(tmp_path):
    out = tmp_path / "gravacao.mp4"
    json_path, md_path = ir._build_report(tmp_path, out, [{"start_seconds": 2, "end_seconds": 8, "score": 0.8, "reasons": ["mudança visual"]}], 20.0, [])
    data = json.loads(json_path.read_text(encoding="utf-8"))
    assert data["privacy"] == "local_only_by_default"
    assert data["semantic_transcription"] == "not_performed"
    assert md_path.exists()
