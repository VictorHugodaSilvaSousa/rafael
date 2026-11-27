from pathlib import Path
import tempfile

from actions.rafael_engine_v2 import (
    voice_command_gateway,
    audio_priority_scheduler,
    file_understanding_pipeline,
    confidence_engine,
    multi_model_router,
    adaptive_learning_v2,
    incremental_indexer,
    rafael_engine_v2,
)


def test_voice_gateway_rearm():
    got = voice_command_gateway("Rafael, volte a me ouvir")
    assert got["ok"] and got["action"] == "rearm"


def test_audio_priority_keeps_voice_high():
    got = audio_priority_scheduler(92, True)
    assert got["priorities"]["voice"] > got["priorities"]["task"]
    assert got["priorities"]["index"] == 0


def test_file_pipeline():
    with tempfile.TemporaryDirectory() as td:
        p = Path(td) / "teste.pdf"
        p.write_bytes(b"%PDF-1.4")
        got = file_understanding_pipeline(str(p))
        assert got["ok"] and got["type"] == "pdf"


def test_confidence_and_router():
    got = confidence_engine("x", evidence=6, conflicts=0, completeness=1)
    assert got["confidence"] >= 0.8
    assert multi_model_router("corrigir bug em Python")["route"] == "code_reasoning"


def test_learning_persists():
    got = adaptive_learning_v2("strategy-test-v140", 1.0)
    assert got["ok"] and got["stats"]["count"] >= 1


def test_incremental_indexer_and_dispatch():
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "a.py").write_text("print('x')", encoding="utf-8")
        first = incremental_indexer(str(root))
        second = incremental_indexer(str(root))
        assert first["ok"] and second["ok"]
        assert rafael_engine_v2({"action": "capabilities"})["count"] >= 25
