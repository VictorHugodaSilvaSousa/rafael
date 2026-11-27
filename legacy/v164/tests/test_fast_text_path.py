"""Resposta rápida: sem Ollama vai direto ao Gemini texto (ou avisa na hora), sem esperar ~12 s."""
import asyncio
import socket
import time
from types import SimpleNamespace

import pytest

import main
from core import gemini_text
from core import llm_client


class _UI:
    muted = True

    def __init__(self):
        self.logs = []

    def write_log(self, message):
        self.logs.append(str(message))

    def set_state(self, state):
        pass


def _core():
    core = object.__new__(main.JarvisLive)
    core.ui = _UI()
    core._asst_name = "Rafael"
    core.speak_error = lambda *a, **k: None
    return core


def test_localhost_becomes_ipv4():
    assert llm_client._normalise_llm_base_url("http://localhost:11434/api") == "http://127.0.0.1:11434"
    assert llm_client._normalise_llm_base_url("http://localhostx.com") == "http://localhostx.com"


def test_probe_is_fast_and_cached(monkeypatch):
    llm_client._REACHABLE_CACHE.clear()
    calls = []

    def refuse(address, timeout):
        calls.append((address, timeout))
        raise ConnectionRefusedError()

    monkeypatch.setattr(socket, "create_connection", refuse)
    started = time.monotonic()
    assert llm_client.local_llm_reachable() is False
    assert llm_client.local_llm_reachable() is False
    assert len(calls) == 1 and calls[0][1] <= 0.5 and time.monotonic() - started < 1
    llm_client._REACHABLE_CACHE.clear()


def test_without_ollama_uses_gemini_text(monkeypatch):
    monkeypatch.setattr(main, "_local_backend_configured", lambda: True)
    monkeypatch.setattr(llm_client, "local_llm_reachable", lambda timeout=0.3: False)
    monkeypatch.setattr(main, "_get_api_key", lambda: "chave")
    monkeypatch.setattr(llm_client, "call_llm", lambda *a, **k: pytest.fail("não devia tentar o Ollama"))
    core = _core()
    async def reply(text):
        return {"text": f"resposta: {text}", "tools": []}

    core._gemini_text_chat = SimpleNamespace(answer_with_tools=reply)
    asyncio.run(core._answer_local_text("explique listas"))
    assert core.ui.logs == ["Rafael: resposta: explique listas"]


def test_without_any_brain_answers_immediately(monkeypatch):
    monkeypatch.setattr(main, "_local_backend_configured", lambda: True)
    monkeypatch.setattr(llm_client, "local_llm_reachable", lambda timeout=0.3: False)
    monkeypatch.setattr(main, "_get_api_key", lambda: "")
    core = _core()
    started = time.monotonic()
    asyncio.run(core._answer_local_text("explique listas"))
    assert time.monotonic() - started < 1
    assert "nenhum cérebro disponível" in core.ui.logs[-1]


def test_gemini_errors_are_reported_not_raised(monkeypatch):
    monkeypatch.setattr(main, "_local_backend_configured", lambda: True)
    monkeypatch.setattr(llm_client, "local_llm_reachable", lambda timeout=0.3: False)
    monkeypatch.setattr(main, "_get_api_key", lambda: "chave")

    async def boom(text):
        raise RuntimeError("quota exceeded")

    core = _core()
    core._gemini_text_chat = SimpleNamespace(answer_with_tools=boom)
    asyncio.run(core._answer_local_text("oi tudo bem com você hoje"))
    assert "não respondeu agora" in core.ui.logs[-1] and "quota" in core.ui.logs[-1]


class _FakeModels:
    def __init__(self):
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append(contents)
        return SimpleNamespace(text=f"r{len(self.calls)}")


def test_gemini_chat_keeps_short_history():
    pytest.importorskip("google.genai")
    models = _FakeModels()
    chat = gemini_text.GeminiTextChat("k", "gemini-x", "Alice", client=SimpleNamespace(models=models))
    assert chat.answer("o que é variável?") == "r1"
    assert chat.answer("e lista?") == "r2"
    second = models.calls[1]
    assert second[0] == {"role": "user", "parts": [{"text": "o que é variável?"}]}
    assert second[1] == {"role": "model", "parts": [{"text": "r1"}]}
    for i in range(30):
        chat.answer(f"p{i}")
    assert len(chat.history) == gemini_text.MAX_TURNS * 2


class _Call:
    def __init__(self, name, args):
        self.name, self.args = name, args


class _ToolModels:
    """1ª resposta pede screen_vision; 2ª responde com o resultado."""

    def __init__(self):
        self.calls = []

    def generate_content(self, model, contents, config):
        self.calls.append(list(contents))
        if len(self.calls) == 1:
            return SimpleNamespace(function_calls=[_Call("screen_vision", {"action": "describe"})], text=None,
                                   candidates=[SimpleNamespace(content={"role": "model", "parts": [{"function_call": {}}]})])
        return SimpleNamespace(function_calls=None, text="Você está no VS Code.", candidates=[])


def test_gemini_text_runs_tools_through_router():
    pytest.importorskip("google.genai")
    ran = []

    async def run_tool(name, args):
        ran.append((name, args))
        return {"ok": True, "description": "VS Code aberto"}

    models = _ToolModels()
    decls = [{"name": "screen_vision", "description": "tela", "parameters": {"type": "OBJECT", "properties": {}}}]
    chat = gemini_text.GeminiTextChat("k", "m", client=SimpleNamespace(models=models), declarations=decls, run_tool=run_tool)
    out = asyncio.run(chat.answer_with_tools("o que tem na minha tela?"))
    assert out == {"text": "Você está no VS Code.", "tools": ["screen_vision"]}
    assert ran == [("screen_vision", {"action": "describe"})]
    response_part = models.calls[1][-1]["parts"][0]["function_response"]
    assert response_part["name"] == "screen_vision" and "VS Code aberto" in response_part["response"]["result"]
    assert chat.history[-1] == {"role": "model", "parts": [{"text": "Você está no VS Code."}]}


def test_gemini_text_rejects_unknown_tools_and_is_bounded():
    pytest.importorskip("google.genai")
    ran = []

    class Loop:
        def generate_content(self, model, contents, config):
            return SimpleNamespace(function_calls=[_Call("formatar_disco", {})], text=None,
                                   candidates=[SimpleNamespace(content={"role": "model", "parts": []})])

    async def run_tool(name, args):
        ran.append(name)

    decls = [{"name": "screen_vision", "description": "tela", "parameters": {"type": "OBJECT", "properties": {}}}]
    chat = gemini_text.GeminiTextChat("k", "m", client=SimpleNamespace(models=Loop()), declarations=decls, run_tool=run_tool)
    out = asyncio.run(chat.answer_with_tools("x"))
    assert ran == [] and "reformular" in out["text"]


def test_gemini_requests_are_bounded():
    pytest.importorskip("google.genai")
    options = gemini_text.fast_http_options()
    assert options.timeout == 20_000 and options.retry_options.attempts == 2
    assert options.retry_options.max_delay <= 2
