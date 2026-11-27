from __future__ import annotations

import ast
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def _top_level_imports(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            names.add(node.module or "")
    return names


def test_numpy_is_not_loaded_at_tts_or_stt_module_import():
    assert "numpy" not in _top_level_imports(ROOT / "core" / "tts.py")
    assert "numpy" not in _top_level_imports(ROOT / "core" / "stt.py")


def test_vision_audio_and_gemini_imports_are_deferred():
    imports = _top_level_imports(ROOT / "actions" / "screen_processor.py")
    assert "numpy" not in imports
    assert "sounddevice" not in imports
    assert "google" not in imports
    assert "google.genai" not in imports
    assert "google.genai.types" not in imports
