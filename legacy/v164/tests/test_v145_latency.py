from __future__ import annotations
from config_helpers import runtime_source
import ast, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

FAST_NAMES = {
    "open_app", "desktop_control", "computer_control", "browser_control",
    "quick_search", "web_search", "quick_notepad", "reminder", "route_planner",
    "file_processor", "student_activity_audit", "student_spreadsheet", "academic_workspace",
    "database_expert", "code_helper", "dev_agent", "media_tools", "youtube_video",
    "resource_telemetry", "system_status", "performance_profile", "voice_rearm",
    "save_memory", "super_agent", "agent_orchestrator",
}


def test_fast_tool_set_is_compact_and_known():
    p = ROOT / "core" / "tool_catalog"
    names = set()
    for f in p.glob("*.py"):
        if f.name == "__init__.py":
            continue
        tree = ast.parse(f.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                keys = [k.value for k in node.keys if isinstance(k, ast.Constant)]
                if "name" in keys:
                    i = keys.index("name")
                    v = node.values[i]
                    if isinstance(v, ast.Constant) and isinstance(v.value, str):
                        names.add(v.value)
    assert FAST_NAMES <= names
    assert len(FAST_NAMES) <= 30


def test_fast_mode_defaults_enabled():
    data = json.loads((ROOT / "config" / "api_keys.example.json").read_text(encoding="utf-8"))
    assert data["fast_voice_mode"] is True
    assert data["speech_pace"] == "normal"


def test_fast_path_mentions_compact_catalog_and_no_output_transcription():
    source = runtime_source(ROOT)
    assert "_fast_voice_tool_declarations()" in source
    assert "if not fast_voice:" in source
    assert "output_audio_transcription" in source
