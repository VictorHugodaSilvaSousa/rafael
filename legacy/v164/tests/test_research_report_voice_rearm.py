from pathlib import Path

from actions.report_builder import build_report
from main import JarvisLive


def test_report_builder_creates_markdown(tmp_path, monkeypatch):
    import actions.report_builder as rb
    monkeypatch.setattr(rb, "REPORT_DIR", tmp_path)
    result = build_report({
        "action": "create",
        "title": "Relatório de teste",
        "content": "Conteúdo principal. https://example.com/fonte",
        "pdf": False,
    })
    assert result["ok"] is True
    assert Path(result["markdown_path"]).exists()
    assert "example.com" in Path(result["markdown_path"]).read_text(encoding="utf-8")


def test_voice_rearm_phrases():
    assert JarvisLive._voice_control_intent("Rafael, volte a me ouvir") == "resume"
    assert JarvisLive._voice_control_intent("Rafael, me escute") == "resume"
    assert JarvisLive._voice_control_intent("ative sua escuta") == "resume"
    assert JarvisLive._voice_control_intent("fique em silêncio") == "silence"
