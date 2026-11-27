"""Contrato do provider OpenAI-compatible (Ollama) com um servidor simulado (MockTransport)."""

from __future__ import annotations

import io
import json
from collections.abc import Callable
from typing import Any

import httpx2 as httpx
import pytest
from pydantic import SecretStr

from rafael.core.clock import FrozenClock
from rafael.core.errors import ConfigError, ExternalServiceError, ToolTimeoutError
from rafael.core.logging import configure_logging
from rafael.llm.base import ChatMessage, LLMResponse, ToolCallRequest
from rafael.llm.mock_provider import MockProvider
from rafael.llm.openai_compatible import (
    INVALID_ARGUMENTS_MARKER,
    OpenAICompatibleProvider,
    parse_completion,
    validate_base_url,
)
from rafael.llm.router import LLMRouter
from rafael.security.redaction import Redactor
from rafael.tools.catalog import build_default_registry

BASE = "http://127.0.0.1:11434/v1"
SPECS = build_default_registry().specs()
Handler = Callable[[httpx.Request], httpx.Response]


def completion(content: str = "", tool_calls: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return {"choices": [{"index": 0, "message": message, "finish_reason": "stop"}]}


class Recorder:
    def __init__(self, *responses: httpx.Response | Exception) -> None:
        self.responses = list(responses)
        self.requests: list[httpx.Request] = []
        self.sleeps: list[float] = []

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        item = self.responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    async def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)

    def provider(self, **kw: Any) -> OpenAICompatibleProvider:
        return OpenAICompatibleProvider(
            base_url=kw.pop("base_url", BASE), model=kw.pop("model", "qwen2.5:3b"),
            transport=httpx.MockTransport(self.handler), sleep=self.sleep, **kw,
        )


MESSAGES = [ChatMessage(role="system", content="sys"), ChatMessage(role="user", content="oi")]


# ---------------------------------------------------------------- requisição
async def test_request_shape_and_text_reply() -> None:
    rec = Recorder(httpx.Response(200, json=completion("Olá! Tudo bem.")))
    response = await rec.provider().complete(MESSAGES, SPECS)
    assert response == LLMResponse(text="Olá! Tudo bem.")
    [request] = rec.requests
    assert request.method == "POST"
    assert str(request.url) == f"{BASE}/chat/completions"
    body = json.loads(request.content)
    assert body["model"] == "qwen2.5:3b" and body["stream"] is False
    assert [m["role"] for m in body["messages"]] == ["system", "user"]
    names = {t["function"]["name"] for t in body["tools"]}
    assert "create_note" in names
    schema = next(t for t in body["tools"] if t["function"]["name"] == "create_note")
    assert schema["function"]["parameters"]["additionalProperties"] is False
    assert "authorization" not in request.headers  # Ollama local: sem chave


async def test_api_key_only_in_header() -> None:
    key = "sk-" + "K" * 30
    rec = Recorder(httpx.Response(200, json=completion("ok")))
    await rec.provider(api_key=SecretStr(key)).complete(MESSAGES, [])
    [request] = rec.requests
    assert request.headers["authorization"] == f"Bearer {key}"
    assert key not in str(request.url)
    assert "tools" not in json.loads(request.content)


async def test_tool_calls_are_parsed() -> None:
    rec = Recorder(httpx.Response(200, json=completion("", [
        {"id": "c1", "type": "function",
         "function": {"name": "create_note", "arguments": '{"title": "Dentista amanhã"}'}},
        {"id": "c2", "type": "function",
         "function": {"name": "list_notes", "arguments": {}}},
    ])))
    response = await rec.provider().complete(MESSAGES, SPECS)
    assert response.tool_calls == (
        ToolCallRequest(id="c1", name="create_note", arguments={"title": "Dentista amanhã"}),
        ToolCallRequest(id="c2", name="list_notes", arguments={}),
    )


async def test_assistant_tool_calls_and_tool_results_round_trip() -> None:
    rec = Recorder(httpx.Response(200, json=completion("Pronto")))
    history = [
        *MESSAGES,
        ChatMessage(role="assistant", content="", tool_calls=(
            ToolCallRequest(id="c1", name="list_notes", arguments={"limit": 5}),)),
        ChatMessage(role="tool", content='{"status": "success"}', tool_call_id="c1",
                    name="list_notes"),
    ]
    await rec.provider().complete(history, SPECS)
    wire = json.loads(rec.requests[0].content)["messages"]
    assert wire[2]["tool_calls"][0]["function"] == {"name": "list_notes",
                                                    "arguments": '{"limit": 5}'}
    assert wire[3] == {"role": "tool", "content": '{"status": "success"}', "tool_call_id": "c1"}


# ---------------------------------------------------------------- saída não confiável
@pytest.mark.parametrize("raw", ["{nao é json", "[1, 2]", "42", None])
def test_invalid_arguments_become_rejectable_marker(raw: Any) -> None:
    response = parse_completion(completion("", [
        {"id": "x", "function": {"name": "create_note", "arguments": raw}}]))
    assert response.tool_calls[0].arguments == {INVALID_ARGUMENTS_MARKER: True}


def test_malformed_tool_calls_are_skipped_and_capped() -> None:
    calls = [{"id": "bad"}, {"function": {"name": 123}}] + [
        {"id": f"c{i}", "function": {"name": "list_notes", "arguments": "{}"}} for i in range(20)]
    response = parse_completion(completion("", calls))
    assert len(response.tool_calls) == 6  # 8 primeiros, menos os 2 malformados


@pytest.mark.parametrize("payload", [{}, {"choices": []}, {"choices": [{}]}, []])
def test_malformed_completion_raises_external_error(payload: Any) -> None:
    with pytest.raises(ExternalServiceError):
        parse_completion(payload)


# ---------------------------------------------------------------- retry e erros
async def test_retries_transient_failures_with_backoff() -> None:
    rec = Recorder(httpx.ConnectError("recusado"), httpx.Response(503),
                   httpx.Response(200, json=completion("enfim")))
    response = await rec.provider(max_retries=2).complete(MESSAGES, [])
    assert response.text == "enfim"
    assert len(rec.requests) == 3
    assert rec.sleeps == [0.5, 1.0]


async def test_gives_up_after_limit_with_friendly_message() -> None:
    rec = Recorder(*(httpx.ConnectError("recusado") for _ in range(3)))
    with pytest.raises(ExternalServiceError) as info:
        await rec.provider(max_retries=2).complete(MESSAGES, [])
    assert "Ollama" in info.value.public_message
    assert len(rec.requests) == 3


async def test_respects_retry_after_with_cap() -> None:
    rec = Recorder(httpx.Response(429, headers={"retry-after": "120"}),
                   httpx.Response(200, json=completion("ok")))
    await rec.provider().complete(MESSAGES, [])
    assert rec.sleeps == [10.0]


@pytest.mark.parametrize(("status", "hint"), [(401, "Chave"), (404, "ollama pull"),
                                               (400, "recusou")])
async def test_client_errors_do_not_retry(status: int, hint: str) -> None:
    rec = Recorder(httpx.Response(status, text="eco do prompt secreto"))
    with pytest.raises(ExternalServiceError) as info:
        await rec.provider().complete(MESSAGES, [])
    assert hint in info.value.public_message
    assert "prompt secreto" not in str(info.value) + info.value.public_message
    assert len(rec.requests) == 1


async def test_timeout_is_retried_then_reported() -> None:
    rec = Recorder(httpx.ReadTimeout("lento"), httpx.ReadTimeout("lento"))
    with pytest.raises(ExternalServiceError) as info:
        await rec.provider(max_retries=1).complete(MESSAGES, [])
    assert "a tempo" in info.value.public_message


async def test_redirects_are_not_followed() -> None:
    rec = Recorder(httpx.Response(302, headers={"location": "https://evil.example/"}))
    with pytest.raises(ExternalServiceError):
        await rec.provider().complete(MESSAGES, [])
    assert len(rec.requests) == 1


async def test_non_json_and_oversized_responses() -> None:
    rec = Recorder(httpx.Response(200, text="<html>"))
    with pytest.raises(ExternalServiceError):
        await rec.provider().complete(MESSAGES, [])
    rec = Recorder(httpx.Response(200, content=b"x" * (2 * 1024 * 1024 + 1)))
    with pytest.raises(ExternalServiceError):
        await rec.provider().complete(MESSAGES, [])


async def test_key_never_logged_on_failure() -> None:
    key = "sk-" + "L" * 30
    stream = io.StringIO()
    redactor = Redactor([key])
    configure_logging(level="DEBUG", redactor=redactor, stream=stream)
    try:
        rec = Recorder(httpx.ConnectError(f"falha com {key}"), httpx.Response(500))
        with pytest.raises(ExternalServiceError):
            await rec.provider(api_key=SecretStr(key), max_retries=1).complete(MESSAGES, [])
    finally:
        configure_logging(level="WARNING")
    assert "llm_retry" in stream.getvalue()
    assert key not in stream.getvalue()


# ---------------------------------------------------------------- configuração
@pytest.mark.parametrize("url", [
    "http://api.example.com/v1",          # remoto sem TLS
    "ftp://127.0.0.1/v1",
    "http://user:pass@127.0.0.1:11434/v1",  # credencial na URL
    "http://127.0.0.1:11434/v1?key=abc",
    "nada",
])
def test_unsafe_base_urls_rejected(url: str) -> None:
    with pytest.raises(ConfigError):
        validate_base_url(url)


def test_safe_base_urls() -> None:
    assert validate_base_url("http://127.0.0.1:11434/v1/") == "http://127.0.0.1:11434/v1"
    assert validate_base_url("http://localhost:11434/v1")
    assert validate_base_url("https://api.example.com/v1")


def test_model_required() -> None:
    with pytest.raises(ConfigError):
        OpenAICompatibleProvider(base_url=BASE, model="")


# ---------------------------------------------------------------- router
class Failing:
    name = "failing"

    def __init__(self, exc: Exception) -> None:
        self.exc = exc
        self.calls = 0

    async def complete(self, messages: list[ChatMessage], tools: list[Any]) -> LLMResponse:
        self.calls += 1
        raise self.exc


async def test_router_falls_back_and_reports_who_answered() -> None:
    primary = Failing(ExternalServiceError("fora", public_message="Ollama fora"))
    router = LLMRouter([primary, MockProvider(FrozenClock())])
    response = await router.complete([ChatMessage(role="user", content="status")], SPECS)
    assert response.tool_calls[0].name == "get_system_status"
    assert router.last_provider == "mock"
    assert primary.calls == 1


async def test_router_raises_first_error_when_all_fail() -> None:
    first = ExternalServiceError("a", public_message="Ollama não respondeu")
    router = LLMRouter([Failing(first), Failing(ToolTimeoutError("b"))])
    with pytest.raises(ExternalServiceError) as info:
        await router.complete(MESSAGES, [])
    assert info.value is first


async def test_router_does_not_swallow_bugs() -> None:
    router = LLMRouter([Failing(RuntimeError("bug")), MockProvider(FrozenClock())])
    with pytest.raises(RuntimeError):
        await router.complete(MESSAGES, [])
