"""Contrato do cliente VoiceStudio (MCP sobre HTTP) contra um servidor simulado."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import httpx2 as httpx
import pytest

from rafael.core.errors import ConfigError, ExternalServiceError, InputValidationError
from rafael.voice.base import VoiceUnavailableError
from rafael.voice.voicestudio import VoiceStudioClient, VoiceStudioTTS

BASE = "http://127.0.0.1:3900"
WAV = b"RIFF" + b"\x00" * 100_000


class FakeVoiceStudio:
    def __init__(self, *, sse: bool = False, audio_url: str = "/audio/out.wav",
                 tool_error: bool = False) -> None:
        self.sse = sse
        self.audio_url = audio_url
        self.tool_error = tool_error
        self.requests: list[httpx.Request] = []
        self.rpc: list[dict[str, Any]] = []

    def _reply(self, payload: dict[str, Any], headers: dict[str, str] | None = None) -> Any:
        if self.sse:
            body = f"event: message\ndata: {json.dumps(payload)}\n\n"
            return httpx.Response(200, text=body, headers={
                "content-type": "text/event-stream", **(headers or {})})
        return httpx.Response(200, json=payload, headers=headers or {})

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if request.method == "GET" and request.url.path == "/.well-known/voicestudio-speech":
            return httpx.Response(200, json={"protocol": "voicestudio.speech.v1"})
        if request.method == "GET" and request.url.path == "/audio/out.wav":
            return httpx.Response(200, content=WAV)
        message = json.loads(request.content)
        self.rpc.append(message)
        method = message["method"]
        if method == "initialize":
            return self._reply({"jsonrpc": "2.0", "id": message["id"], "result": {
                "protocolVersion": "2025-06-18", "capabilities": {}}},
                {"mcp-session-id": "sess-42"})
        if method == "notifications/initialized":
            return httpx.Response(202)
        assert request.headers["mcp-session-id"] == "sess-42"
        name = message["params"]["name"]
        if self.tool_error:
            result: dict[str, Any] = {"isError": True, "content": [{"type": "text",
                                                                    "text": "falhou"}]}
        elif name == "generate_speech":
            result = {"content": [{"type": "text", "text": json.dumps(
                {"audio_url": self.audio_url, "output_path": "C:/x.wav"})}]}
        elif name == "clone_voice":
            result = {"structuredContent": {"profile_id": "vs-rafael-1"}}
        else:
            result = {"structuredContent": {"voices": ["demo"]}}
        return self._reply({"jsonrpc": "2.0", "id": message["id"], "result": result})


def client(fake: FakeVoiceStudio) -> VoiceStudioClient:
    return VoiceStudioClient(BASE, transport=httpx.MockTransport(fake.handler))


@pytest.mark.parametrize("sse", [False, True])
async def test_generate_speech_handshake_and_audio(sse: bool) -> None:
    fake = FakeVoiceStudio(sse=sse)
    tts = VoiceStudioTTS(client(fake), "vs-rafael-1")
    chunks = [chunk async for chunk in tts.synthesize("Olá, eu sou o Rafael.")]
    assert b"".join(chunks) == WAV
    assert len(chunks) > 1  # entregue em pedaços
    methods = [m["method"] for m in fake.rpc]
    assert methods == ["initialize", "notifications/initialized", "tools/call"]
    call = fake.rpc[-1]["params"]
    assert call["name"] == "generate_speech"
    assert call["arguments"]["profile_id"] == "vs-rafael-1"
    assert call["arguments"]["text"] == "Olá, eu sou o Rafael."


async def test_session_reused_between_calls() -> None:
    fake = FakeVoiceStudio()
    c = client(fake)
    await c.list_voices()
    await c.list_voices()
    assert [m["method"] for m in fake.rpc].count("initialize") == 1


async def test_clone_voice(tmp_path: Path) -> None:
    reference = tmp_path / "minha_voz.wav"
    reference.write_bytes(WAV)
    fake = FakeVoiceStudio()
    assert await client(fake).clone_voice(reference) == "vs-rafael-1"
    assert fake.rpc[-1]["params"]["arguments"]["ref_audio_path"] == str(reference.resolve())


@pytest.mark.parametrize(("name", "content"), [("voz.exe", b"MZ"), ("nao_existe.wav", None)])
async def test_clone_voice_rejects_bad_reference(tmp_path: Path, name: str,
                                                 content: bytes | None) -> None:
    path = tmp_path / name
    if content is not None:
        path.write_bytes(content)
    fake = FakeVoiceStudio()
    with pytest.raises(InputValidationError):
        await client(fake).clone_voice(path)
    assert fake.rpc == []


@pytest.mark.parametrize("url", ["http://192.168.0.10:3900", "https://voicestudio.example.com",
                                 "ftp://127.0.0.1:3900"])
def test_only_loopback_base_url(url: str) -> None:
    with pytest.raises(ConfigError):
        VoiceStudioClient(url)


async def test_remote_audio_url_is_refused() -> None:
    fake = FakeVoiceStudio(audio_url="http://evil.example/out.wav")
    with pytest.raises(ConfigError):
        await client(fake).synthesize_bytes("oi", None)
    assert not [r for r in fake.requests if r.url.host == "evil.example"]


async def test_tool_error() -> None:
    with pytest.raises(ExternalServiceError):
        await client(FakeVoiceStudio(tool_error=True)).synthesize_bytes("oi", None)


async def test_not_running_is_reported_clearly() -> None:
    def down(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("recusado")

    c = VoiceStudioClient(BASE, transport=httpx.MockTransport(down))
    assert await c.available() is False
    with pytest.raises(VoiceUnavailableError) as info:
        await c.list_voices()
    assert "não está rodando" in info.value.public_message
