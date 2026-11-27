"""Ver a tela: OCR, achar/clicar texto com aprovação, descrição com ou sem modelo de visão."""
import json
from types import SimpleNamespace

import pytest

from actions import screen_vision as sv
from core import human_approval

LINES = [
    {"text": "Arquivo Editar Exibir", "words": [
        {"t": "Arquivo", "x": 10, "y": 5, "w": 60, "h": 20},
        {"t": "Editar", "x": 80, "y": 5, "w": 50, "h": 20},
        {"t": "Exibir", "x": 140, "y": 5, "w": 50, "h": 20}]},
    {"text": "Salvar como", "words": [
        {"t": "Salvar", "x": 300, "y": 400, "w": 60, "h": 22},
        {"t": "como", "x": 365, "y": 400, "w": 40, "h": 22}]},
]


@pytest.fixture()
def fake_screen(monkeypatch):
    clicks = []
    monkeypatch.setattr(sv, "capture_screen", lambda: SimpleNamespace(copy=lambda: None))
    monkeypatch.setattr(sv, "ocr_image", lambda image: LINES)
    monkeypatch.setattr(sv, "active_window", lambda: {"title": "Bloco de notas", "process": "notepad.exe"})
    monkeypatch.setattr(sv, "click", lambda x, y: clicks.append((x, y)))
    return clicks


def test_read_text_and_window(fake_screen):
    result = sv.screen_vision({"action": "read_text"})
    assert result["ok"] and result["text"] == "Arquivo Editar Exibir\nSalvar como"
    assert result["window"]["process"] == "notepad.exe"


def test_find_text_ignores_accents_and_case_and_returns_center(fake_screen):
    hits = sv.screen_vision({"action": "find_text", "text": "SALVAR como"})["matches"]
    assert hits == [{"text": "Salvar como", "line": "Salvar como", "x": 352, "y": 411, "box": [300, 400, 105, 22]}]
    assert sv.screen_vision({"action": "find_text", "text": "exibír"})["found"] is True
    assert sv.screen_vision({"action": "find_text", "text": "Fechar"})["found"] is False


def test_click_text_clicks_center(fake_screen):
    result = sv.screen_vision({"action": "click_text", "text": "Editar"})
    assert result["ok"] and fake_screen == [(105, 15)]
    assert sv.screen_vision({"action": "click_text", "text": "inexistente"})["ok"] is False
    assert fake_screen == [(105, 15)]


def test_describe_falls_back_to_ocr_without_vision_model(fake_screen, monkeypatch):
    def no_model(image, question=""):
        raise LookupError("sem modelo")

    monkeypatch.setattr(sv, "describe_image", no_model)
    result = sv.screen_vision({"action": "describe"})
    assert result["source"] == "ocr" and "Salvar como" in result["text"]


def test_describe_uses_vision_model_when_present(fake_screen, monkeypatch):
    monkeypatch.setattr(sv, "describe_image", lambda image, question="": "Um bloco de notas aberto.")
    result = sv.screen_vision({"action": "describe", "question": "o que tem aqui?"})
    assert result == {"ok": True, "window": {"title": "Bloco de notas", "process": "notepad.exe"},
                      "source": "vision_model", "description": "Um bloco de notas aberto."}


def test_ocr_error_is_reported(monkeypatch):
    def broken(image):
        raise RuntimeError("OCR do Windows falhou: sem idioma")

    monkeypatch.setattr(sv, "capture_screen", lambda: object())
    monkeypatch.setattr(sv, "active_window", lambda: {"title": "", "process": ""})
    monkeypatch.setattr(sv, "ocr_image", broken)
    assert "sem idioma" in sv.screen_vision({"action": "read_text"})["message"]


def test_vision_model_detection(monkeypatch):
    import core.llm_client as llm

    monkeypatch.setattr(llm, "get_llm_settings", lambda: ("http://127.0.0.1:11434", "llama3.2:3b"))
    monkeypatch.setattr(llm, "_ollama_models", lambda url: ["llama3.2:3b", "qwen2.5vl:3b"])
    assert sv._vision_model() == ("http://127.0.0.1:11434", "qwen2.5vl:3b")
    monkeypatch.setattr(llm, "_ollama_models", lambda url: ["llama3.2:3b"])
    assert sv._vision_model() is None


def test_ocr_script_never_receives_the_path_in_the_command(monkeypatch, tmp_path):
    seen = {}

    def fake_run(command, **kwargs):
        seen["command"], seen["env"] = command, kwargs["env"]
        return SimpleNamespace(returncode=0, stdout=json.dumps({"lines": {"text": "Oi", "words": {"t": "Oi", "x": 1, "y": 2, "w": 3, "h": 4}}}).encode(), stderr=b"")

    class Img:
        def save(self, path, format):
            open(path, "wb").write(b"png")

    monkeypatch.setattr(sv.sys, "platform", "win32")
    monkeypatch.setattr(sv.subprocess, "run", fake_run)
    lines = sv.ocr_image(Img())
    assert lines == [{"text": "Oi", "words": [{"t": "Oi", "x": 1, "y": 2, "w": 3, "h": 4}]}]  # objeto único → lista
    path = seen["env"]["RAFAEL_OCR_IMAGE"]
    assert path not in " ".join(seen["command"])
    from pathlib import Path
    assert not Path(path).exists()  # imagem temporária apagada


def test_click_text_requires_human_approval():
    human_approval.revoke_grants()
    asked = []
    decision = human_approval.gate_tool_call("screen_vision", {"action": "click_text", "text": "OK"},
                                             lambda text, timeout: asked.append(text) or False)
    assert decision.allowed is False and asked
    assert human_approval.gate_tool_call("screen_vision", {"action": "read_text"}, None).allowed


def test_screen_vision_is_in_both_catalogs():
    from core.tool_catalog import TOOL_DECLARATIONS as full
    from core.tool_catalog.fast_voice import TOOL_DECLARATIONS as fast
    assert "screen_vision" in {t["name"] for t in full} and "screen_vision" in {t["name"] for t in fast}


def test_describe_prefers_ollama_then_gemini_then_ocr(fake_screen, monkeypatch):
    def none(image, question=""):
        raise LookupError("não disponível")

    monkeypatch.setattr(sv, "describe_image", none)
    monkeypatch.setattr(sv, "describe_with_gemini", lambda image, question="": "Você está no WhatsApp.")
    assert sv.screen_vision({"action": "describe"})["source"] == "gemini_vision"

    def broken(image, question=""):
        raise RuntimeError("cota")

    monkeypatch.setattr(sv, "describe_with_gemini", broken)
    assert sv.screen_vision({"action": "describe"})["source"] == "ocr"


def test_gemini_vision_needs_key(monkeypatch):
    from core import secret_store
    monkeypatch.setattr(secret_store, "gemini_api_key", lambda *a, **k: "")
    with pytest.raises(LookupError):
        sv.describe_with_gemini(object())


@pytest.mark.parametrize("text, expected", [
    ("veja minha tela", True), ("Rafael, o que tem na tela?", True), ("leia o que está no monitor", True),
    ("analise minha tela por favor", True), ("descreva a tela", True),
    ("comprei uma tela nova", False), ("abra o bloco de notas", False),
])
def test_screen_request_detection(text, expected):
    import main
    assert main._is_screen_request(text) is expected


def test_screen_request_is_answered_not_refused(fake_screen, monkeypatch):
    import asyncio
    import main

    monkeypatch.setattr(sv, "describe_image", lambda image, question="": "Um editor de código aberto.")
    logs = []
    core = object.__new__(main.JarvisLive)
    core.ui = SimpleNamespace(muted=True, write_log=logs.append, set_state=lambda s: None)
    core._asst_name = "Rafael"
    asyncio.run(core._answer_local_text("Rafael, veja minha tela"))
    assert logs[-1] == "Rafael: Um editor de código aberto."
    assert not any("Não consigo analisar a tela" in line for line in logs)


def test_live_screen_capture_works_without_mss(monkeypatch):
    from actions import screen_processor as sp

    class Shot:
        def save(self, buffer, format):
            buffer.write(b"\x89PNGfake")

    import sys
    monkeypatch.setattr(sp, "_MSS", False)
    monkeypatch.setitem(sys.modules, "mss", None)  # import mss → ImportError
    monkeypatch.setattr("PIL.ImageGrab.grab", lambda: Shot())
    monkeypatch.setattr(sp, "_compress", lambda data, fmt: (data, "image/png"))
    assert sp._capture_screen() == (b"\x89PNGfake", "image/png")
