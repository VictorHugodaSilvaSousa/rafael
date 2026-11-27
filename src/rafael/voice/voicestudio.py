"""Cliente do VoiceStudio local (MCP sobre HTTP em ``http://127.0.0.1:3900/mcp/``).

Usado para falar com uma voz clonada (``generate_speech``), criar perfis a partir de um
áudio do usuário (``clone_voice``) e listar vozes (``list_voices``).

Regras:
- **só loopback**: o VoiceStudio roda neste PC; nenhuma URL remota é aceita (voz só local);
- o áudio gerado é baixado de ``audio_url``, que também precisa ser loopback, com limite de
  tamanho; caminhos de arquivo devolvidos pelo serviço não são lidos;
- respostas MCP podem vir como JSON ou como SSE (``text/event-stream``): ambos são aceitos.

Implementado a partir da documentação pública do VoiceStudio. **Não foi testado contra uma
instalação real** (só contra um servidor simulado nos testes de contrato).
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx2 as httpx

from rafael import __version__
from rafael.config.settings import is_loopback
from rafael.core.errors import ConfigError, ExternalServiceError, InputValidationError
from rafael.core.logging import get_logger
from rafael.voice.base import VoiceUnavailableError

log = get_logger(__name__)

PROTOCOL_VERSION = "2025-06-18"
MAX_AUDIO_BYTES = 20 * 1024 * 1024
CHUNK_BYTES = 32 * 1024
ALLOWED_REFERENCE_SUFFIXES = frozenset({".wav", ".mp3", ".flac", ".ogg", ".m4a"})
MAX_REFERENCE_BYTES = 50 * 1024 * 1024


def _require_loopback(url: str, what: str) -> str:
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not is_loopback(parts.hostname or ""):
        raise ConfigError(f"{what} fora deste PC",
                          public_message="O VoiceStudio precisa rodar neste PC "
                          "(http://127.0.0.1:...). Voz remota não é permitida.")
    return url


def _check_reference(reference: Path) -> Path:
    try:
        path = reference.resolve(strict=True)
    except OSError:
        raise InputValidationError("referência inexistente",
                                   public_message="Arquivo de áudio não encontrado.") from None
    if path.suffix.lower() not in ALLOWED_REFERENCE_SUFFIXES:
        raise InputValidationError(
            "formato de referência",
            public_message="Use um áudio .wav, .mp3, .flac, .ogg ou .m4a.")
    if not path.is_file() or path.stat().st_size > MAX_REFERENCE_BYTES:
        raise InputValidationError("referência inválida ou grande demais",
                                   public_message="Áudio inválido ou maior que 50 MB.")
    return path


def _parse_mcp_body(response: httpx.Response) -> dict[str, Any]:
    """Aceita resposta JSON direta ou SSE (pega a última mensagem ``data:``)."""
    content_type = response.headers.get("content-type", "")
    if "text/event-stream" in content_type:
        payloads = [line[5:].strip() for line in response.text.splitlines()
                    if line.startswith("data:")]
        if not payloads:
            raise ExternalServiceError("SSE sem dados")
        data: Any = json.loads(payloads[-1])
    else:
        data = response.json()
    if not isinstance(data, dict):
        raise ExternalServiceError("resposta MCP inválida")
    return data


def _tool_payload(result: dict[str, Any]) -> dict[str, Any]:
    """Extrai o conteúdo útil de um ``tools/call`` (structuredContent ou texto JSON)."""
    if result.get("isError"):
        raise ExternalServiceError("VoiceStudio devolveu erro na ferramenta",
                                   public_message="O VoiceStudio recusou o pedido.")
    structured = result.get("structuredContent")
    if isinstance(structured, dict):
        return structured
    for item in result.get("content") or []:
        if isinstance(item, dict) and item.get("type") == "text":
            try:
                parsed = json.loads(item.get("text") or "")
            except json.JSONDecodeError:
                continue
            if isinstance(parsed, dict):
                return parsed
    raise ExternalServiceError("resultado do VoiceStudio sem conteúdo legível")


class VoiceStudioClient:
    def __init__(self, base_url: str, *, transport: httpx.AsyncBaseTransport | None = None,
                 timeout_seconds: float = 120.0) -> None:
        self.base_url = _require_loopback(base_url.rstrip("/"), "voicestudio_url")
        self._endpoint = self.base_url + "/mcp/"
        self._transport = transport
        self._timeout = timeout_seconds
        self._session_id: str | None = None
        self._next_id = 0

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=httpx.Timeout(self._timeout, connect=3.0),
                                 transport=self._transport, follow_redirects=False)

    async def available(self) -> bool:
        try:
            async with self._client() as client:
                response = await client.get(self.base_url + "/.well-known/voicestudio-speech")
        except httpx.HTTPError:
            return False
        return response.status_code == 200

    async def _rpc(self, client: httpx.AsyncClient, method: str,
                   params: dict[str, Any] | None = None, *, notify: bool = False) -> Any:
        message: dict[str, Any] = {"jsonrpc": "2.0", "method": method}
        if params is not None:
            message["params"] = params
        if not notify:
            self._next_id += 1
            message["id"] = self._next_id
        headers = {"Accept": "application/json, text/event-stream",
                   "MCP-Protocol-Version": PROTOCOL_VERSION}
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        try:
            response = await client.post(self._endpoint, json=message, headers=headers)
        except httpx.HTTPError as exc:
            raise VoiceUnavailableError(
                f"VoiceStudio inacessível: {type(exc).__name__}",
                public_message="O VoiceStudio não está rodando neste PC.") from None
        if response.status_code >= 400:
            raise ExternalServiceError(f"VoiceStudio HTTP {response.status_code}",
                                       public_message="O VoiceStudio recusou o pedido.")
        session = response.headers.get("mcp-session-id")
        if session:
            self._session_id = session
        if notify or response.status_code == 202 or not response.content:
            return None
        data = _parse_mcp_body(response)
        if "error" in data:
            raise ExternalServiceError(f"VoiceStudio erro RPC em {method}",
                                       public_message="O VoiceStudio devolveu um erro.")
        return data.get("result")

    async def _ensure_session(self, client: httpx.AsyncClient) -> None:
        if self._session_id is not None:
            return
        await self._rpc(client, "initialize", {
            "protocolVersion": PROTOCOL_VERSION, "capabilities": {},
            "clientInfo": {"name": "rafael", "version": __version__},
        })
        await self._rpc(client, "notifications/initialized", notify=True)

    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        async with self._client() as client:
            await self._ensure_session(client)
            result = await self._rpc(client, "tools/call",
                                     {"name": name, "arguments": arguments})
        if not isinstance(result, dict):
            raise ExternalServiceError(f"tools/call {name} sem resultado")
        return _tool_payload(result)

    # ------------------------------------------------------------------ alto nível
    async def list_voices(self) -> Any:
        return await self.call_tool("list_voices", {})

    async def clone_voice(self, reference: Path) -> str:
        """Cria um perfil a partir de um áudio local do usuário. Devolve o ``profile_id``."""
        path = await asyncio.to_thread(_check_reference, reference)
        payload = await self.call_tool("clone_voice", {"ref_audio_path": str(path)})
        profile_id = payload.get("profile_id")
        if not isinstance(profile_id, str) or not profile_id:
            raise ExternalServiceError("clone_voice sem profile_id")
        return profile_id

    async def synthesize_bytes(self, text: str, profile_id: str | None) -> bytes:
        arguments: dict[str, Any] = {"text": text, "format": "wav", "language": "pt"}
        if profile_id:
            arguments["profile_id"] = profile_id
        payload = await self.call_tool("generate_speech", arguments)
        audio_url = payload.get("audio_url")
        if not isinstance(audio_url, str):
            raise ExternalServiceError("generate_speech sem audio_url")
        url = _require_loopback(urljoin(self.base_url + "/", audio_url), "audio_url")
        async with self._client() as client:
            response = await client.get(url)
        if response.status_code != 200 or len(response.content) > MAX_AUDIO_BYTES:
            raise ExternalServiceError("falha ao baixar o áudio gerado",
                                       public_message="O VoiceStudio não entregou o áudio.")
        return response.content


class VoiceStudioTTS:
    """``TextToSpeech`` sobre o VoiceStudio, com um perfil (voz clonada) opcional."""

    def __init__(self, client: VoiceStudioClient, profile_id: str | None) -> None:
        self.name = "voicestudio"
        self._client = client
        self._profile_id = profile_id

    async def synthesize(self, text: str) -> AsyncIterator[bytes]:
        audio = await self._client.synthesize_bytes(text, self._profile_id)
        for start in range(0, len(audio), CHUNK_BYTES):
            yield audio[start:start + CHUNK_BYTES]
